"""LangGraph workflow for the StudioAgent.

Graph topology (all paths terminate at END; recursion limit is set as a second guard):

  validate_request -> understand_intent -> create_plan -> select_tool -> execute_tool
  execute_tool -> validate_output | retry | fallback | fail
  validate_output -> finalize | retry | fallback | fail
  retry -> execute_tool (at most `max_retries` times)
  fallback -> execute_tool (at most once)
"""
from __future__ import annotations

import asyncio
import base64
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from langgraph.graph import END, StateGraph

from ..config import Settings
from ..logging_setup import log_event
from ..presets import PRESETS
from ..providers.base import (
    BACKGROUND_REPLACE,
    IMAGE_EDIT,
    TASK_TYPES,
    TEXT_TO_IMAGE,
    ConfigurationRequired,
    ImageProvider,
    ProviderError,
    calculate_cost,
    get_tool,
)
from .state import AgentState, RequestValidationError, validate_request
from .tools import rank_tools, select_primary_and_fallback

logger = logging.getLogger(__name__)

STEP_LABELS = {
    "validate_request": "Validate request and image",
    "understand_intent": "Understand intent",
    "create_plan": "Create execution plan",
    "select_tool": "Select tool",
    "execute_tool": "Execute generation",
    "validate_output": "Validate output",
    "retry": "Retry after recoverable failure",
    "fallback": "Switch to fallback tool",
    "finalize": "Record metrics and return asset",
    "fail": "Terminate with failure",
}

SYSTEM_PROMPT = """You are the planning component of an e-commerce product imagery agent.
Given a user request, decide which task applies and write one precise image generation prompt.
Task types:
- text_to_image: create a new image from text only (only valid when no input image exists).
- image_edit: modify the uploaded image while keeping the product recognisable (colour, style, retouching).
- background_replace: keep the product unchanged and replace only the background or scene.
Rules for refined_prompt: describe subject, setting, lighting, camera and style in one paragraph under 80 words.
Never invent brand names or logos. Preserve the product exactly for image_edit and background_replace.
Respond with JSON: {"task_type": string, "refined_prompt": string, "product": string, "style": string, "reasoning": string}."""

BACKGROUND_WORDS = ("background", "backdrop", "scene", "setting", "studio", "surface", "environment", "on a table")


@dataclass
class AgentDeps:
    settings: Settings
    providers: dict[str, ImageProvider]
    mcp: Any  # object exposing: async call(tool, arguments) -> dict
    spent_today: Callable[[], float] = lambda: 0.0
    on_step: Callable[[dict[str, Any]], Awaitable[None]] | None = None
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    max_retries: int | None = None
    extra: dict = field(default_factory=dict)

    @property
    def retries_allowed(self) -> int:
        value = self.settings.max_retries if self.max_retries is None else self.max_retries
        return min(max(value, 0), 2)


def heuristic_intent(prompt: str, preset: str | None, has_image: bool) -> dict:
    text = prompt.lower()
    if not has_image:
        task = TEXT_TO_IMAGE
    elif preset and PRESETS[preset].task_hint == BACKGROUND_REPLACE:
        task = BACKGROUND_REPLACE
    elif any(w in text for w in BACKGROUND_WORDS):
        task = BACKGROUND_REPLACE
    else:
        task = IMAGE_EDIT
    base = PRESETS[preset].prompt if preset else ""
    refined = f"{base} {prompt}".strip()
    return {"task_type": task, "refined_prompt": refined, "source": "heuristic"}


def route_after_attempt(state: AgentState, deps: AgentDeps, success_target: str) -> str:
    """Shared routing for execute_tool and validate_output. Bounded by retry and fallback counters."""
    if success_target == "validate_output" and state.get("output"):
        return "validate_output"
    if success_target == "finalize" and state.get("output_valid"):
        return "finalize"
    if state.get("error_recoverable") and not state.get("fallback_used") \
            and state.get("retries", 0) < deps.retries_allowed:
        return "retry"
    if state.get("fallback_tool") and not state.get("fallback_used") and state.get("error_code") != "configuration_required":
        return "fallback"
    return "fail"


def build_graph(deps: AgentDeps):
    s = deps.settings

    def instrumented(name: str, fn: Callable[[AgentState], Awaitable[dict]]):
        async def wrapper(state: AgentState) -> dict:
            started = time.perf_counter()
            update = await fn(state)
            detail = update.pop("_detail", "")
            status = update.pop("_status", "ok")
            entry = {
                "node": name,
                "label": STEP_LABELS[name],
                "status": status,
                "duration_ms": int((time.perf_counter() - started) * 1000),
                "detail": detail,
            }
            update["timeline"] = [entry]
            log_event(logger, "agent_step", job_id=state.get("job_id"), **entry)
            if deps.on_step:
                try:
                    await deps.on_step(entry)
                except Exception:  # noqa: BLE001
                    logger.exception("on_step callback failed")
            return update

        return wrapper

    async def validate_request_node(state: AgentState) -> dict:
        try:
            validate_request(state["prompt"], state.get("image"), state.get("preset"),
                             state.get("quality_mode", "balanced"), s)
        except RequestValidationError as exc:
            return {"status": "failed", "error": str(exc), "error_code": exc.code, "_status": "error",
                    "_detail": str(exc)}
        meta: dict = {}
        if state.get("image") is not None:
            try:
                meta = await deps.mcp.call("inspect_image",
                                           {"image_base64": base64.b64encode(state["image"]).decode()})
            except Exception as exc:  # noqa: BLE001
                return {"status": "failed", "error": f"Image could not be inspected: {exc}",
                        "error_code": "validation_error", "_status": "error", "_detail": str(exc)[:160]}
            if min(meta["width"], meta["height"]) < s.min_image_px or max(meta["width"], meta["height"]) > s.max_image_px:
                msg = (f"Image dimensions {meta['width']}x{meta['height']} outside allowed range "
                       f"{s.min_image_px}-{s.max_image_px}px")
                return {"status": "failed", "error": msg, "error_code": "validation_error", "_status": "error",
                        "_detail": msg}
        return {"input_meta": meta, "status": "running",
                "_detail": (f"MCP inspect_image: {meta['width']}x{meta['height']} {meta['format']}"
                            if meta else "Text-only request")}

    async def understand_intent_node(state: AgentState) -> dict:
        has_image = state.get("image") is not None
        preset = state.get("preset")
        user_prompt = state.get("prompt", "").strip()
        gemini = deps.providers.get("gemini")
        intent: dict | None = None
        note = ""
        if gemini is not None and gemini.is_configured():
            user_msg = (f"User request: {user_prompt or '(none)'}\nInput image provided: {has_image}\n"
                        f"Preset guidance: {PRESETS[preset].prompt if preset else '(none)'}")
            try:
                data = await gemini.complete_json(SYSTEM_PROMPT, user_msg, s.llm_timeout_seconds)
                task = data.get("task_type")
                refined = str(data.get("refined_prompt", "")).strip()
                if task in TASK_TYPES and refined:
                    intent = {**data, "source": "gemini"}
                else:
                    note = "LLM output incomplete; heuristic used"
            except ProviderError as exc:
                note = f"LLM unavailable ({exc}); heuristic used"
        else:
            note = "GEMINI_API_KEY not set; heuristic intent used"
        if intent is None:
            intent = heuristic_intent(user_prompt, preset, has_image)
        # Hard constraints independent of the LLM.
        if not has_image:
            intent["task_type"] = TEXT_TO_IMAGE
        elif intent["task_type"] == TEXT_TO_IMAGE:
            intent["task_type"] = IMAGE_EDIT
        detail = f"{intent['task_type']} via {intent['source']}" + (f" ({note})" if note else "")
        return {"intent": intent, "task_type": intent["task_type"],
                "refined_prompt": intent["refined_prompt"], "_detail": detail,
                "_status": "warning" if note else "ok"}

    async def create_plan_node(state: AgentState) -> dict:
        task = state["task_type"]
        steps = ["validate input", f"select tool for {task}", "generate image"]
        steps += ["inspect output through MCP", "record cost and latency"]
        plan = {
            "task_type": task,
            "quality_mode": state.get("quality_mode", "balanced"),
            "prompt": state["refined_prompt"],
            "steps": steps,
            "max_retries": deps.retries_allowed,
            "fallback_enabled": True,
        }
        return {"plan": plan, "_detail": f"{len(steps)} steps, up to {deps.retries_allowed} retries"}

    async def select_tool_node(state: AgentState) -> dict:
        configured = {n for n, p in deps.providers.items() if p.is_image_configured()}
        meta = state.get("input_meta") or {}
        mp = (meta.get("width", 1024) * meta.get("height", 1024)) / 1_000_000 if meta else 1.0
        ranked = rank_tools(state["task_type"], state.get("quality_mode", "balanced"), configured,
                            s.max_cost_per_request_usd, mp)
        primary, fallback = select_primary_and_fallback(ranked)
        if primary is None:
            any_for_task = rank_tools(state["task_type"], state.get("quality_mode", "balanced"),
                                      {"cloudflare", "fal", "gemini"}, 1e9, mp)
            if any_for_task and configured:
                msg = "Estimated cost exceeds the per-request budget limit"
                code = "budget_exceeded"
            else:
                msg = "No image provider configured. Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN on the server."
                code = "configuration_required"
            return {"status": "failed", "error": msg, "error_code": code, "_status": "error", "_detail": msg}
        est = calculate_cost(primary, mp)
        spent = deps.spent_today()
        if spent + est > s.daily_budget_usd:
            msg = f"Daily budget of ${s.daily_budget_usd:.2f} would be exceeded"
            return {"status": "failed", "error": msg, "error_code": "budget_exceeded", "_status": "error",
                    "_detail": msg}
        return {"current_tool": primary.name, "fallback_tool": fallback.name if fallback else None,
                "candidates": [t.name for t in ranked], "attempts": 0, "retries": 0, "fallback_used": False,
                "cost_usd": 0.0, "cost_is_estimated": True,
                "_detail": f"{primary.name} (est. ${est:.3f}); fallback: {fallback.name if fallback else 'none'}"}

    async def execute_tool_node(state: AgentState) -> dict:
        tool = get_tool(state["current_tool"])
        provider = deps.providers[tool.provider]
        attempts = state.get("attempts", 0) + 1
        try:
            result = await provider.run(tool, state["task_type"], state["refined_prompt"], state.get("image"),
                                        state.get("image_mime"), s.provider_timeout_seconds)
        except ConfigurationRequired as exc:
            return {"attempts": attempts, "output": None, "error": str(exc), "error_code": "configuration_required",
                    "error_recoverable": False, "_status": "error", "_detail": f"{tool.name}: {exc}"}
        except ProviderError as exc:
            return {"attempts": attempts, "output": None, "error": str(exc), "error_code": "generation_failed",
                    "error_recoverable": exc.recoverable, "_status": "error", "_detail": f"{tool.name}: {exc}"}
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected provider failure")
            return {"attempts": attempts, "output": None, "error": f"Unexpected provider failure: {type(exc).__name__}",
                    "error_code": "generation_failed", "error_recoverable": False, "_status": "error",
                    "_detail": type(exc).__name__}
        return {"attempts": attempts, "output": result.image, "output_mime": result.mime,
                "cost_usd": state.get("cost_usd", 0.0) + result.cost_usd,
                "cost_is_estimated": result.cost_is_estimated, "provider_used": tool.provider,
                "model_used": tool.model, "error": None, "error_code": None, "error_recoverable": False,
                "_detail": f"{tool.name} attempt {attempts}"}

    async def validate_output_node(state: AgentState) -> dict:
        try:
            meta = await deps.mcp.call("inspect_image", {"image_base64": base64.b64encode(state["output"]).decode()})
        except Exception as exc:  # noqa: BLE001
            return {"output_valid": False, "error": f"Output could not be decoded: {str(exc)[:120]}",
                    "error_code": "output_invalid", "error_recoverable": True, "_status": "error",
                    "_detail": "Output not a valid image"}
        problems = []
        if min(meta["width"], meta["height"]) < 256:
            problems.append("resolution below 256px")
        if meta["luma_stddev"] < 2.0:
            problems.append("image appears blank")
        if problems:
            msg = "Output failed validation: " + ", ".join(problems)
            return {"output_valid": False, "output_meta": meta, "error": msg, "error_code": "output_invalid",
                    "error_recoverable": True, "_status": "error", "_detail": msg}
        return {"output_valid": True, "output_meta": meta, "error": None, "error_code": None,
                "_detail": f"MCP inspect_image: {meta['width']}x{meta['height']} {meta['format']}"}

    async def retry_node(state: AgentState) -> dict:
        n = state.get("retries", 0) + 1
        await deps.sleep(s.retry_backoff_seconds * n)
        return {"retries": n, "output": None, "output_valid": False,
                "_status": "warning", "_detail": f"Retry {n} of {deps.retries_allowed}: {state.get('error')}"}

    async def fallback_node(state: AgentState) -> dict:
        return {"current_tool": state["fallback_tool"], "fallback_used": True, "output": None,
                "output_valid": False, "error_recoverable": False, "_status": "warning",
                "_detail": f"{state['current_tool']} -> {state['fallback_tool']}: {state.get('error')}"}

    async def finalize_node(state: AgentState) -> dict:
        return {"status": "success", "_detail": f"cost ${state.get('cost_usd', 0):.4f} (estimated)"}

    async def fail_node(state: AgentState) -> dict:
        return {"status": "failed", "output": None, "_status": "error", "_detail": state.get("error") or "failed"}

    g = StateGraph(AgentState)
    nodes = {
        "validate_request": validate_request_node, "understand_intent": understand_intent_node,
        "create_plan": create_plan_node, "select_tool": select_tool_node, "execute_tool": execute_tool_node,
        "validate_output": validate_output_node, "retry": retry_node, "fallback": fallback_node,
        "finalize": finalize_node, "fail": fail_node,
    }
    for name, fn in nodes.items():
        g.add_node(name, instrumented(name, fn))
    g.set_entry_point("validate_request")

    def failed_or(next_node: str):
        def _route(state: AgentState) -> str:
            return "fail" if state.get("status") == "failed" else next_node
        return _route

    g.add_conditional_edges("validate_request", failed_or("understand_intent"),
                            {"fail": "fail", "understand_intent": "understand_intent"})
    g.add_edge("understand_intent", "create_plan")
    g.add_edge("create_plan", "select_tool")
    g.add_conditional_edges("select_tool", failed_or("execute_tool"), {"fail": "fail", "execute_tool": "execute_tool"})
    targets = {"validate_output": "validate_output", "finalize": "finalize", "retry": "retry",
               "fallback": "fallback", "fail": "fail"}
    g.add_conditional_edges("execute_tool", lambda st: route_after_attempt(st, deps, "validate_output"), targets)
    g.add_conditional_edges("validate_output", lambda st: route_after_attempt(st, deps, "finalize"), targets)
    g.add_edge("retry", "execute_tool")
    g.add_edge("fallback", "execute_tool")
    g.add_edge("finalize", END)
    g.add_edge("fail", END)
    return g.compile()


async def run_agent(deps: AgentDeps, initial: AgentState) -> AgentState:
    graph = build_graph(deps)
    started = time.perf_counter()
    state: AgentState = {"status": "running", "timeline": [], "retries": 0, "attempts": 0, "fallback_used": False,
                         "cost_usd": 0.0, "cost_is_estimated": True, **initial}
    final = await graph.ainvoke(state, config={"recursion_limit": 25})
    final["latency_ms"] = int((time.perf_counter() - started) * 1000)
    return final
