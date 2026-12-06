"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, Loader2, RefreshCw, Trash2, XCircle } from "lucide-react";
import { api, imageUrl, type Generation } from "@/lib/api";

type Props = { onOpen: (g: Generation) => void; onChanged: () => void };

export default function History({ onOpen, onChanged }: Props) {
  const [items, setItems] = useState<Generation[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setItems((await api.history()).items);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load history");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const remove = async (id: string) => {
    try {
      await api.remove(id);
      setItems((cur) => cur?.filter((g) => g.id !== id) ?? null);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  };

  return (
    <div className="mx-auto max-w-7xl p-4">
      <div className="mb-4 flex items-center justify-between">
        <p className="text-sm text-muted">Every run is stored with its latency, estimated cost and outcome.</p>
        <button className="btn-ghost" onClick={load} disabled={loading}>
          {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}Refresh
        </button>
      </div>
      {error && <div role="alert" className="mb-4 rounded-md border border-danger/40 bg-danger/10 p-3 text-sm text-danger">{error}</div>}
      {items === null && !error && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => <div key={i} className="skeleton h-56 rounded-lg" />)}
        </div>
      )}
      {items?.length === 0 && <div className="card p-8 text-center text-sm text-muted">No generations yet. Run one from the workspace.</div>}
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {items?.map((g) => (
          <li key={g.id} className="card overflow-hidden">
            <div className="flex aspect-[16/10] items-center justify-center bg-bg">
              {g.has_output ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={imageUrl(g.id)} alt={g.prompt} loading="lazy" className="h-full w-full object-cover" />
              ) : (
                <span className="px-4 text-center text-xs text-muted">{g.status === "failed" ? g.error || "Failed" : g.status}</span>
              )}
            </div>
            <div className="space-y-2 p-3">
              <div className="flex items-center gap-2 text-xs">
                {g.status === "success" ? <CheckCircle2 size={14} className="text-success" /> : <XCircle size={14} className="text-danger" />}
                <span className="text-muted">{new Date(g.created_at).toLocaleString()}</span>
                {g.accepted !== undefined && g.accepted !== null && (
                  <span className="ml-auto rounded border border-border px-1.5 py-0.5 text-muted">{g.accepted ? "Accepted" : "Rejected"}</span>
                )}
              </div>
              <p className="line-clamp-2 text-sm">{g.prompt || g.preset}</p>
              <div className="flex flex-wrap gap-x-3 text-xs text-muted">
                <span>{g.task_type ?? "n/a"}</span>
                <span>{(g.latency_ms / 1000).toFixed(1)} s</span>
                <span>${g.cost_usd.toFixed(4)} est.</span>
                {g.retries > 0 && <span>{g.retries} retries</span>}
                {g.fallback_used && <span>fallback</span>}
                {g.cache_hit && <span>cached</span>}
              </div>
              <div className="flex gap-2 pt-1">
                <button className="btn-ghost !py-1.5 flex-1" onClick={() => onOpen(g)}><ExternalLink size={14} />Open</button>
                <button className="btn-ghost !py-1.5" onClick={() => remove(g.id)} aria-label="Delete generation"><Trash2 size={14} /></button>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
