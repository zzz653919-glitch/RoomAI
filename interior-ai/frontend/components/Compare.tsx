"use client";
import { useState } from "react";

/** Before/after slider. Works with mouse, touch and keyboard. */
export default function Compare({ before, after }: { before: string; after: string }) {
  const [pos, setPos] = useState(50);
  return (
    <div className="relative overflow-hidden rounded-2xl bg-lavender select-none">
      <img src={after} alt="Redesigned room" className="block w-full" />
      <img src={before} alt="Original room" className="absolute inset-0 h-full w-full object-cover"
        style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }} />
      <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow" style={{ left: `${pos}%` }}>
        <div className="absolute top-1/2 left-1/2 grid h-9 w-9 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-white text-brand shadow-lg">⇔</div>
      </div>
      <span className="absolute top-3 left-3 rounded-full bg-navy/70 px-3 py-1 text-xs text-white">Before</span>
      <span className="absolute top-3 right-3 rounded-full bg-brand/90 px-3 py-1 text-xs text-white">After</span>
      <input type="range" min={0} max={100} value={pos} aria-label="Compare before and after"
        onChange={(e) => setPos(Number(e.target.value))}
        className="absolute inset-0 h-full w-full cursor-ew-resize opacity-0" />
    </div>
  );
}
