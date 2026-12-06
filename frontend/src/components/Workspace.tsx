"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Download,
  ImagePlus,
  Loader2,
  Play,
  RotateCcw,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from "lucide-react";
import BeforeAfter from "./BeforeAfter";
import Timeline from "./Timeline";
import MetricsBar from "./MetricsBar";
import {
  api,
  ApiError,
  downloadImage,
  imageUrl,
  type AppConfig,
  type Generation,
  type Job,
  type Metrics,
  type TimelineEntry,
} from "@/lib/api";

const MODES = [
  { id: "fast", label: "Fast", hint: "Lowest cost and latency" },
  { id: "balanced", label: "Balanced", hint: "Default trade-off" },
  { id: "quality", label: "Quality", hint: "Highest fidelity" },
];

type Props = { config: AppConfig | null; metrics: Metrics | null; loaded: Generation | null; onChanged: () => void };

export default function Workspace({ config, metrics, loaded, onChanged }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [prompt, setPrompt] = useState("");
  const [preset, setPreset] = useState<string | null>(null);
  const [mode, setMode] = useState("balanced");
  const [dragging, setDragging] = useState(false);
  const [running, setRunning] = useState(false);
  const [timeline, setTimeline] = useState<TimelineEntry[]>([]);
  const [gen, setGen] = useState<Generation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [format, setFormat] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  useEffect(() => {
    if (!loaded) return;
    api
      .generation(loaded.id)
      .then((g) => {
        setGen(g);
        setTimeline(g.timeline ?? []);
        setPrompt(g.prompt);
        setPreset(g.preset);
        setPreview(null);
        setFile(null);
        setError(g.status === "failed" ? g.error : null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load generation"));
  }, [loaded]);

  const chooseFile = (f: File | null) => {
    setError(null);
    if (!f) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(f.type)) {
      setError("Unsupported file type. Use PNG, JPEG or WebP.");
      return;
    }
    const max = config?.limits.max_upload_mb ?? 8;
    if (f.size > max * 1024 * 1024) {
      setError(`File exceeds the ${max} MB upload limit.`);
      return;
    }
    if (preview) URL.revokeObjectURL(preview);
    setFile(f);
    setPreview(URL.createObjectURL(f));
    setGen(null);
    setTimeline([]);
  };

  const reset = () => {
    if (preview) URL.revokeObjectURL(preview);
    setFile(null);
    setPreview(null);
    setGen(null);
    setTimeline([]);
    setPrompt("");
    setPreset(null);
    setError(null);
    setNotice(null);
  };

  const poll = (jobId: string) => {
    timer.current = setTimeout(async () => {
      try {
        const job: Job = await api.job(jobId);
        setTimeline(job.timeline ?? []);
        if (job.status === "success" || job.status === "failed") {
          setRunning(false);
          if (job.generation_id) setGen(await api.generation(job.generation_id));
          if (job.status === "failed") setError(job.error || "Generation failed");
          onChanged();
          return;
        }
        poll(jobId);
      } catch (e) {
        setRunning(false);
        setError(e instanceof Error ? e.message : "Lost connection to the backend");
      }
    }, 1000);
  };

  const canRun = !!config?.generation_enabled && !running && (prompt.trim().length > 0 || (!!preset && !!file)) && !(preset && !file);

  const run = async () => {
    setError(null);
    setNotice(null);
    setGen(null);
    setTimeline([]);
    setRunning(true);
    const form = new FormData();
    form.set("prompt", prompt);
    form.set("quality_mode", mode);
    if (preset) form.set("preset", preset);
    if (file) form.set("image", file);
    try {
      const { job_id } = await api.create(form);
      poll(job_id);
    } catch (e) {
      setRunning(false);
      setError(e instanceof ApiError ? e.message : "Request failed");
    }
  };

  const sendFeedback = async (accepted: boolean) => {
    if (!gen) return;
    try {
      await api.feedback(gen.id, accepted);
      setGen({ ...gen, accepted });
      setNotice(accepted ? "Result marked as accepted." : "Result marked as rejected.");
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Feedback failed");
    }
  };

  const doDownload = async () => {
    if (!gen) return;
    try {
      await downloadImage(gen.id, format || undefined);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Download failed");
    }
  };

  const removeGen = async () => {
    if (!gen) return;
    try {
      await api.remove(gen.id);
      setGen(null);
      setTimeline([]);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  };

  const beforeSrc = preview ?? (gen?.has_input ? imageUrl(gen.id, "input") : null);
  const afterSrc = gen?.has_output ? imageUrl(gen.id, "output") : null;
  const needsConfig = config && !config.generation_enabled;

  return (
    <div className="mx-auto grid max-w-7xl gap-4 p-4 lg:grid-cols-[minmax(320px,400px)_1fr]">
      <section className="space-y-4" aria-label="Generation controls">
        {needsConfig && (
          <div role="status" className="flex gap-3 rounded-md border border-warn/40 bg-warn/10 p-3 text-sm text-warn">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" />
            <div>
              Configuration required. Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in the backend environment to enable generation.
            </div>
          </div>
        )}

        <div className="card p-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="label">Source image</span>
            {file && (
              <button className="text-xs text-muted hover:text-text" onClick={() => { setFile(null); if (preview) URL.revokeObjectURL(preview); setPreview(null); }}>
                Remove
              </button>
            )}
          </div>
          <div
            role="button"
            tabIndex={0}
            aria-label="Upload image"
            onClick={() => inputRef.current?.click()}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); chooseFile(e.dataTransfer.files[0] ?? null); }}
            className={`flex aspect-[4/3] cursor-pointer flex-col items-center justify-center overflow-hidden rounded-md border border-dashed transition-colors ${
              dragging ? "border-accent bg-primary/10" : "border-border hover:border-muted"
            }`}
          >
            {preview ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={preview} alt="Selected source" className="h-full w-full object-contain" />
            ) : (
              <div className="flex flex-col items-center gap-2 px-4 text-center text-sm text-muted">
                <ImagePlus size={22} />
                <span>Drop a product image or click to browse</span>
                <span className="text-xs">PNG, JPEG or WebP, up to {config?.limits.max_upload_mb ?? 8} MB. Optional for text-to-image.</span>
              </div>
            )}
          </div>
          <input ref={inputRef} type="file" accept="image/png,image/jpeg,image/webp" className="hidden"
            onChange={(e) => { chooseFile(e.target.files?.[0] ?? null); e.target.value = ""; }} />
        </div>

        <div className="card space-y-3 p-4">
          <label htmlFor="prompt" className="label">Prompt</label>
          <textarea
            id="prompt"
            value={prompt}
            maxLength={config?.limits.max_prompt_chars ?? 1000}
            onChange={(e) => setPrompt(e.target.value)}
            rows={4}
            placeholder={file ? "Describe the edit or the new background" : "Describe the product image to generate"}
            className="input resize-none"
          />
          <div className="text-right text-xs text-muted">{prompt.length} / {config?.limits.max_prompt_chars ?? 1000}</div>

          <div>
            <span className="label">Photography preset</span>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {(config?.presets ?? []).map((p) => (
                <button
                  key={p.id}
                  title={p.description}
                  aria-pressed={preset === p.id}
                  onClick={() => setPreset(preset === p.id ? null : p.id)}
                  className={`rounded-md border px-2.5 py-2 text-left text-xs transition-colors ${
                    preset === p.id ? "border-accent bg-primary/15 text-text" : "border-border text-muted hover:border-muted hover:text-text"
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
            {preset && !file && <p className="mt-2 text-xs text-warn">Presets require an uploaded image.</p>}
          </div>

          <div>
            <span className="label">Quality mode</span>
            <div className="mt-2 grid grid-cols-3 gap-1 rounded-md border border-border p-1" role="radiogroup" aria-label="Quality mode">
              {MODES.map((m) => (
                <button key={m.id} role="radio" aria-checked={mode === m.id} title={m.hint} onClick={() => setMode(m.id)}
                  className={`rounded px-2 py-1.5 text-xs transition-colors ${mode === m.id ? "bg-primary text-white" : "text-muted hover:text-text"}`}>
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex gap-2 pt-1">
            <button className="btn-primary flex-1" disabled={!canRun} onClick={run}>
              {running ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />}
              {running ? "Running" : "Generate"}
            </button>
            <button className="btn-ghost" onClick={reset} disabled={running} aria-label="Reset workspace" title="Reset">
              <RotateCcw size={16} />
            </button>
          </div>
        </div>
      </section>

      <section className="min-w-0 space-y-4" aria-label="Results">
        <MetricsBar gen={gen} metrics={metrics} running={running} />

        {error && (
          <div role="alert" className="flex gap-3 rounded-md border border-danger/40 bg-danger/10 p-3 text-sm text-danger">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {notice && <div role="status" className="rounded-md border border-border bg-surface px-3 py-2 text-sm text-muted">{notice}</div>}

        <div className="card p-4">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <span className="label">Before and after</span>
            {gen?.has_output && (
              <div className="ml-auto flex flex-wrap items-center gap-2">
                <select aria-label="Download format" value={format} onChange={(e) => setFormat(e.target.value)} className="input !w-auto !py-1.5 text-xs">
                  <option value="">Original format</option>
                  <option value="png">PNG</option>
                  <option value="jpeg">JPEG</option>
                  <option value="webp">WebP</option>
                </select>
                <button className="btn-ghost !py-1.5" onClick={doDownload}><Download size={14} />Download</button>
                <button className="btn-ghost !py-1.5" onClick={removeGen} aria-label="Delete generation" title="Delete"><Trash2 size={14} /></button>
              </div>
            )}
          </div>
          <BeforeAfter before={beforeSrc} after={afterSrc} running={running} />
          {gen?.status === "success" && (
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-border pt-3">
              <span className="text-sm text-muted">Is this result usable?</span>
              <button className={gen.accepted === true ? "btn-primary !py-1.5" : "btn-ghost !py-1.5"} onClick={() => sendFeedback(true)} aria-pressed={gen.accepted === true}>
                <ThumbsUp size={14} />Accept
              </button>
              <button className={gen.accepted === false ? "btn-primary !py-1.5" : "btn-ghost !py-1.5"} onClick={() => sendFeedback(false)} aria-pressed={gen.accepted === false}>
                <ThumbsDown size={14} />Reject
              </button>
            </div>
          )}
          {gen?.refined_prompt && (
            <p className="mt-3 text-xs text-muted"><span className="font-medium text-text">Prompt used:</span> {gen.refined_prompt}</p>
          )}
        </div>

        <div className="card p-4">
          <span className="label">Agent activity</span>
          <Timeline entries={timeline} running={running} />
        </div>
      </section>
    </div>
  );
}
