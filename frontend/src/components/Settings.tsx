"use client";

import { useEffect, useState } from "react";
import { Check, Eye, EyeOff, Save } from "lucide-react";
import { API_URL, getToken, setToken, type AppConfig, type Health } from "@/lib/api";

function Status({ ok, label }: { ok: boolean; label: string }) {
  return (
    <div className="flex items-center justify-between border-b border-border py-2 text-sm last:border-0">
      <span className="text-muted">{label}</span>
      <span className={ok ? "text-success" : "text-warn"}>{ok ? "Connected" : "Not configured"}</span>
    </div>
  );
}

export default function Settings({ config, health, onChanged }: { config: AppConfig | null; health: Health | null; onChanged: () => void }) {
  const [token, setTokenValue] = useState("");
  const [show, setShow] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => setTokenValue(getToken()), []);

  const save = () => {
    setToken(token.trim());
    setSaved(true);
    onChanged();
    setTimeout(() => setSaved(false), 2000);
  };

  return (
    <div className="mx-auto grid max-w-5xl gap-4 p-4 md:grid-cols-2">
      <section className="card p-4">
        <h2 className="mb-2 text-sm font-semibold">Services</h2>
        <div className="mb-3 break-all font-mono text-xs text-muted">{API_URL}</div>
        <Status ok={!!health?.database.ok} label={`Database (${health?.database.dialect ?? "unknown"})`} />
        <Status ok={!!health?.redis.ok} label={`Redis (${health?.redis.backend ?? "unknown"})`} />
        <Status ok={!!config?.providers.cloudflare} label="Cloudflare Workers AI (image)" />
        <Status ok={!!config?.providers.gemini} label="Gemini LLM (planning)" />
        <Status ok={!!config?.providers.fal} label="fal.ai (paid, optional)" />
        {health && !health.redis.ok && (
          <p className="mt-3 text-xs text-muted">Redis is unreachable. The backend uses an in-memory fallback for job state and caching, which is not shared across processes.</p>
        )}
      </section>

      <section className="card p-4">
        <h2 className="mb-2 text-sm font-semibold">Access token</h2>
        <p className="mb-3 text-xs text-muted">
          {config?.access_token_required
            ? "This backend requires an access token for generation requests."
            : "This backend does not require an access token."}{" "}
          The token is stored in this browser only. Provider API keys are never sent to the browser.
        </p>
        <div className="flex gap-2">
          <div className="relative flex-1">
            <input type={show ? "text" : "password"} value={token} onChange={(e) => setTokenValue(e.target.value)} className="input pr-9" placeholder="Access token" aria-label="Access token" />
            <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide token" : "Show token"} className="absolute right-2 top-1/2 -translate-y-1/2 text-muted hover:text-text">
              {show ? <EyeOff size={14} /> : <Eye size={14} />}
            </button>
          </div>
          <button className="btn-primary" onClick={save}>{saved ? <Check size={14} /> : <Save size={14} />}{saved ? "Saved" : "Save"}</button>
        </div>
      </section>

      <section className="card p-4">
        <h2 className="mb-2 text-sm font-semibold">Spending limits</h2>
        {config ? (
          <dl className="space-y-2 text-sm">
            {[
              ["Daily generation limit", `${config.limits.generations_today ?? 0} / ${config.limits.daily_generation_limit ?? 25}`],
              ["Daily budget", `$${config.limits.daily_budget_usd.toFixed(2)}`],
              ["Spent today (estimated)", `$${config.limits.spent_today_usd.toFixed(4)}`],
              ["Max cost per request", `$${config.limits.max_cost_per_request_usd.toFixed(2)}`],
              ["Max retries", String(config.limits.max_retries)],
              ["Upload limit", `${config.limits.max_upload_mb} MB`],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between"><dt className="text-muted">{k}</dt><dd className="tabular-nums">{v}</dd></div>
            ))}
          </dl>
        ) : <div className="skeleton h-24 rounded" />}
        <p className="mt-3 text-xs text-muted">{config?.cost_note}</p>
      </section>

      <section className="card overflow-x-auto p-4">
        <h2 className="mb-2 text-sm font-semibold">Registered tools</h2>
        <table className="w-full text-left text-xs">
          <thead className="text-muted"><tr><th className="py-1 pr-2 font-medium">Tool</th><th className="pr-2 font-medium">Tier</th><th className="pr-2 font-medium">Est. cost</th><th className="font-medium">State</th></tr></thead>
          <tbody>
            {config?.tools.map((t) => (
              <tr key={t.name} className="border-t border-border">
                <td className="py-1.5 pr-2 font-mono">{t.name}</td>
                <td className="pr-2">{t.tier}</td>
                <td className="pr-2 tabular-nums">${t.est_cost_usd.toFixed(3)}</td>
                <td className={t.available ? "text-success" : "text-muted"}>{t.available ? "Available" : "Needs key"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
