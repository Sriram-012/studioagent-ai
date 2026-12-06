"use client";

import { useRef, useState } from "react";
import { ImageIcon } from "lucide-react";

type Props = { before: string | null; after: string | null; running: boolean };

export default function BeforeAfter({ before, after, running }: Props) {
  const [pos, setPos] = useState(50);
  const [mode, setMode] = useState<"slider" | "side">("slider");
  const box = useRef<HTMLDivElement>(null);

  if (running) {
    return <div className="skeleton aspect-[4/3] w-full rounded-md" role="status" aria-label="Generating" />;
  }
  if (!after) {
    return (
      <div className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-2 rounded-md border border-dashed border-border text-sm text-muted">
        <ImageIcon size={22} />
        <span>The generated image will appear here</span>
      </div>
    );
  }

  const move = (clientX: number) => {
    const r = box.current?.getBoundingClientRect();
    if (!r) return;
    setPos(Math.min(100, Math.max(0, ((clientX - r.left) / r.width) * 100)));
  };

  return (
    <div>
      <div className="mb-2 flex gap-1 text-xs" role="tablist" aria-label="Comparison mode">
        {(["slider", "side"] as const).map((m) => (
          <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
            className={`rounded px-2 py-1 ${mode === m ? "bg-white/10 text-text" : "text-muted hover:text-text"}`}>
            {m === "slider" ? "Slider" : "Side by side"}
          </button>
        ))}
      </div>
      {mode === "side" || !before ? (
        <div className={`grid gap-3 ${before ? "sm:grid-cols-2" : ""}`}>
          {before && (
            <figure>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={before} alt="Original" className="aspect-square w-full rounded-md bg-bg object-contain" />
              <figcaption className="mt-1 text-xs text-muted">Before</figcaption>
            </figure>
          )}
          <figure>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={after} alt="Generated" className="aspect-square w-full rounded-md bg-bg object-contain" />
            <figcaption className="mt-1 text-xs text-muted">After</figcaption>
          </figure>
        </div>
      ) : (
        <div
          ref={box}
          className="relative mx-auto aspect-square w-full max-w-[640px] touch-none select-none overflow-hidden rounded-md bg-bg"
          onPointerMove={(e) => e.buttons === 1 && move(e.clientX)}
          onPointerDown={(e) => { (e.target as HTMLElement).setPointerCapture?.(e.pointerId); move(e.clientX); }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={after} alt="Generated" className="absolute inset-0 h-full w-full object-contain" draggable={false} />
          <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={before} alt="Original" className="h-full w-full bg-bg object-contain" draggable={false} />
          </div>
          <div className="absolute inset-y-0 w-px bg-accent" style={{ left: `${pos}%` }} />
          <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(Number(e.target.value))}
            aria-label="Comparison position" className="absolute inset-x-4 bottom-3 accent-[#6366F1]" />
          <span className="absolute left-2 top-2 rounded bg-black/60 px-1.5 py-0.5 text-xs">Before</span>
          <span className="absolute right-2 top-2 rounded bg-black/60 px-1.5 py-0.5 text-xs">After</span>
        </div>
      )}
    </div>
  );
}
