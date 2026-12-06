import { Activity, Coins, Gauge, ThumbsUp } from "lucide-react";
import type { Generation, Metrics } from "@/lib/api";

function pct(v: number | null | undefined) {
  return v === null || v === undefined ? "n/a" : `${(v * 100).toFixed(0)}%`;
}

export default function MetricsBar({ gen, metrics, running }: { gen: Generation | null; metrics: Metrics | null; running: boolean }) {
  const items = [
    {
      icon: Gauge,
      label: "Latency",
      value: running ? "Measuring" : gen && gen.latency_ms ? `${(gen.latency_ms / 1000).toFixed(1)} s` : gen?.cache_hit ? "Cached" : "n/a",
      sub: metrics?.avg_latency_ms ? `avg ${(metrics.avg_latency_ms / 1000).toFixed(1)} s` : "",
    },
    {
      icon: Coins,
      label: "Cost (estimated)",
      value: gen ? `$${gen.cost_usd.toFixed(4)}` : "n/a",
      sub: metrics ? `total $${metrics.total_cost_usd.toFixed(3)}` : "",
    },
    {
      icon: Activity,
      label: "Task success",
      value: pct(metrics?.task_success_rate),
      sub: metrics ? `${metrics.successful} of ${metrics.total_generations} runs` : "",
    },
    {
      icon: ThumbsUp,
      label: "Acceptance",
      value: pct(metrics?.acceptance_rate),
      sub: metrics ? `${metrics.feedback_accepted} accepted, ${metrics.feedback_rejected} rejected` : "",
    },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      {items.map(({ icon: Icon, label, value, sub }) => (
        <div key={label} className="card px-3 py-2.5">
          <div className="flex items-center gap-2 text-xs text-muted">
            <Icon size={14} />
            {label}
          </div>
          <div className="mt-1 text-lg font-semibold tabular-nums">{value}</div>
          <div className="h-4 truncate text-xs text-muted">{sub}</div>
        </div>
      ))}
    </div>
  );
}
