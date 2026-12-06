import { AlertCircle, CheckCircle2, CircleDot, Loader2 } from "lucide-react";
import type { TimelineEntry } from "@/lib/api";

export default function Timeline({ entries, running }: { entries: TimelineEntry[]; running: boolean }) {
  if (!entries.length && !running) {
    return <p className="mt-3 text-sm text-muted">No run yet. Each agent step, retry and fallback is recorded here.</p>;
  }
  return (
    <ol className="mt-3 space-y-3" aria-live="polite">
      {entries.map((e, i) => {
        const Icon = e.status === "error" ? AlertCircle : e.status === "warning" ? CircleDot : CheckCircle2;
        const color = e.status === "error" ? "text-danger" : e.status === "warning" ? "text-warn" : "text-success";
        return (
          <li key={`${e.node}-${i}`} className="flex gap-3">
            <Icon size={16} className={`mt-0.5 shrink-0 ${color}`} />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm">{e.label}</span>
                <span className="shrink-0 font-mono text-xs text-muted">{e.duration_ms} ms</span>
              </div>
              {e.detail && <p className="break-words text-xs text-muted">{e.detail}</p>}
            </div>
          </li>
        );
      })}
      {running && (
        <li className="flex items-center gap-3 text-sm text-muted">
          <Loader2 size={16} className="animate-spin text-accent" />
          Working
        </li>
      )}
    </ol>
  );
}
