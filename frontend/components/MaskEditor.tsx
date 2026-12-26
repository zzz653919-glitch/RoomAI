"use client";
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { api, imageUrl } from "@/lib/api";

export type Item = { name: string; box: number[] };
export type MaskHandle = { getMask: () => Promise<Blob | null> };

/** Paint the area to change, or draw a box and let OpenCV find the object in it. */
const MaskEditor = forwardRef<MaskHandle, { imageId: string; width: number; height: number; items: Item[] }>(
  function MaskEditor({ imageId, width, height, items }, ref) {
    const canvas = useRef<HTMLCanvasElement>(null);
    const start = useRef<{ x: number; y: number } | null>(null);
    const painted = useRef(false);
    const [mode, setMode] = useState<"brush" | "box" | "erase">("brush");
    const [size, setSize] = useState(40);
    const [rect, setRect] = useState<number[] | null>(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const clear = () => {
      canvas.current?.getContext("2d")?.clearRect(0, 0, width, height);
      painted.current = false;
    };
    useEffect(clear, [imageId, width, height]);

    useImperativeHandle(ref, () => ({
      async getMask() {
        if (!painted.current || !canvas.current) return null;
        const out = document.createElement("canvas");
        out.width = width; out.height = height;
        const ctx = out.getContext("2d")!;
        ctx.drawImage(canvas.current, 0, 0);
        ctx.globalCompositeOperation = "source-in";
        ctx.fillStyle = "white"; ctx.fillRect(0, 0, width, height);
        ctx.globalCompositeOperation = "destination-over";
        ctx.fillStyle = "black"; ctx.fillRect(0, 0, width, height);
        return new Promise<Blob | null>((r) => out.toBlob(r, "image/png"));
      },
    }));

    async function smart(box: number[]) {
      setBusy(true); setError("");
      try {
        const { id } = await api<{ id: string }>("/masks/smart", "POST", { image_id: imageId, box });
        const img = new Image();
        img.src = imageUrl(id);
        await img.decode();
        const tmp = document.createElement("canvas");
        tmp.width = width; tmp.height = height;
        const t = tmp.getContext("2d")!;
        t.drawImage(img, 0, 0, width, height);
        const data = t.getImageData(0, 0, width, height);
        for (let i = 0; i < data.data.length; i += 4) {
          const on = data.data[i] > 127;
          data.data.set([124, 58, 237, on ? 255 : 0], i);
        }
        t.putImageData(data, 0, 0);
        canvas.current!.getContext("2d")!.drawImage(tmp, 0, 0);
        painted.current = true;
      } catch (e) { setError((e as Error).message); }
      setBusy(false);
    }

    const point = (e: React.PointerEvent) => {
      const b = canvas.current!.getBoundingClientRect();
      return { x: ((e.clientX - b.left) / b.width) * width, y: ((e.clientY - b.top) / b.height) * height };
    };
    function draw(from: { x: number; y: number }, to: { x: number; y: number }) {
      const ctx = canvas.current!.getContext("2d")!;
      ctx.globalCompositeOperation = mode === "erase" ? "destination-out" : "source-over";
      ctx.strokeStyle = "rgb(124,58,237)";
      ctx.lineCap = "round"; ctx.lineJoin = "round";
      ctx.lineWidth = (size / 600) * width;
      ctx.beginPath(); ctx.moveTo(from.x, from.y); ctx.lineTo(to.x + 0.1, to.y + 0.1); ctx.stroke();
      ctx.globalCompositeOperation = "source-over";
      if (mode === "brush") painted.current = true;
    }

    return (
      <div>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {(["brush", "box", "erase"] as const).map((m) => (
            <button key={m} type="button" className={mode === m ? "chip-on" : "chip"} onClick={() => setMode(m)}>
              {m === "brush" ? "Brush" : m === "box" ? "Smart select" : "Eraser"}
            </button>
          ))}
          <button type="button" className="chip" onClick={clear}>Clear</button>
          <label className="flex items-center gap-2 text-sm text-muted">
            Size <input type="range" min={10} max={120} value={size} onChange={(e) => setSize(+e.target.value)} />
          </label>
          {busy && <span className="text-sm text-brand">Finding object…</span>}
        </div>
        {items.length > 0 && (
          <div className="mb-3 flex flex-wrap gap-2">
            <span className="text-sm text-muted">Detected:</span>
            {items.map((it, i) => (
              <button key={i} type="button" className="chip" disabled={busy} onClick={() => smart(it.box)}>{it.name}</button>
            ))}
          </div>
        )}
        {error && <p className="error mb-3">{error}</p>}
        <div className="relative overflow-hidden rounded-2xl">
          <img src={imageUrl(imageId)} alt="Your room" className="block w-full" />
          <canvas ref={canvas} width={width} height={height}
            className="absolute inset-0 h-full w-full cursor-crosshair touch-none opacity-50"
            onPointerDown={(e) => {
              e.currentTarget.setPointerCapture(e.pointerId);
              start.current = point(e);
              if (mode !== "box") draw(start.current, start.current);
            }}
            onPointerMove={(e) => {
              if (!start.current) return;
              const p = point(e);
              if (mode === "box") {
                const s = start.current;
                setRect([Math.min(s.x, p.x) / width, Math.min(s.y, p.y) / height, Math.max(s.x, p.x) / width, Math.max(s.y, p.y) / height]);
              } else { draw(start.current, p); start.current = p; }
            }}
            onPointerUp={() => {
              start.current = null;
              if (mode === "box" && rect) smart(rect.map((v) => Math.min(1, Math.max(0, v))));
              setRect(null);
            }} />
          {rect && <div className="pointer-events-none absolute border-2 border-dashed border-white"
            style={{ left: `${rect[0] * 100}%`, top: `${rect[1] * 100}%`, width: `${(rect[2] - rect[0]) * 100}%`, height: `${(rect[3] - rect[1]) * 100}%` }} />}
        </div>
      </div>
    );
  },
);
export default MaskEditor;
