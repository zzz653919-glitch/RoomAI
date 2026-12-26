"use client";
import { useEffect, useRef, useState } from "react";
import MaskEditor, { Item, MaskHandle } from "@/components/MaskEditor";
import Gallery from "@/components/Gallery";
import { api, fileForm, imageUrl, Job, Project, waitForJob } from "@/lib/api";

const COLORS = ["white", "beige", "warm grey", "sage green", "navy blue", "terracotta", "lavender", "black", "natural oak"];
const FURNITURE = ["", "Mid-century", "Solid wood", "Upholstered", "Metal and glass", "Low-profile", "Vintage", "Modular"];

export default function Designer() {
  const [options, setOptions] = useState<any>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [image, setImage] = useState<{ id: string; width: number; height: number } | null>(null);
  const [form, setForm] = useState({
    tool: "redesign", room_type: "Living room", style: "Modern", colors: [] as string[], furniture_style: "",
    description: "", count: 1, strength: 0.85, structure: 0.6, fast: true, low_memory: false, project_id: "",
  });
  const [analysis, setAnalysis] = useState<{ lighting: string; structure: string; suggestions: string[]; items: Item[] } | null>(null);
  const [paintColor, setPaintColor] = useState("#c9b8e8");
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [ids, setIds] = useState<string[]>([]);
  const [version, setVersion] = useState(0);
  const [recording, setRecording] = useState<MediaRecorder | null>(null);
  const mask = useRef<MaskHandle>(null);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));

  useEffect(() => {
    api("/options").then((o) => {
      setOptions(o);
      set({ fast: o.fast_available, low_memory: o.hardware.ram_gb > 0 && o.hardware.ram_gb < 16 });
    }).catch((e) => setError(e.message));
    api<Project[]>("/projects").then(setProjects).catch(() => {});
  }, []);

  const needsMask = options?.tools.find((t: any) => t.id === form.tool)?.needs_mask ?? false;

  async function guard(label: string, fn: () => Promise<void>) {
    setBusy(label); setError("");
    try { await fn(); } catch (e) { setError((e as Error).message); }
    setBusy(""); setJob(null);
  }

  const upload = (file?: File) => file && guard("Uploading", async () => {
    setImage(await api("/images", "POST", fileForm(file, file.name)));
    setAnalysis(null); setIds([]);
  });

  const analyze = () => guard("Analysing", async () => {
    const { job_id } = await api("/analyze", "POST", { image_id: image!.id });
    const done = await waitForJob(job_id, setJob);
    if (done.status === "done") {
      setAnalysis(done.result);
      const match = options.rooms.find((r: string) => r.toLowerCase() === done.result.room_type.toLowerCase());
      if (match) set({ room_type: match });
    }
  });

  async function uploadMask() {
    const blob = await mask.current?.getMask();
    if (!blob) throw new Error("Mark the area to change first (brush or smart select).");
    return (await api("/masks", "POST", fileForm(blob, "mask.png"))).id as string;
  }

  const generate = () => guard("Generating", async () => {
    const mask_id = needsMask ? await uploadMask() : null;
    const { job_id } = await api("/generate", "POST", {
      ...form, image_id: image!.id, mask_id, project_id: form.project_id || null,
      analysis: analysis ? `${analysis.structure}; ${analysis.lighting}`.slice(0, 800) : "",
    });
    const done = await waitForJob(job_id, setJob);
    if (done.status === "done") { setIds(done.result.design_ids); setVersion((v) => v + 1); }
  });

  const paint = () => guard("Painting", async () => {
    const mask_id = await uploadMask();
    const { design_id } = await api("/paint", "POST", { image_id: image!.id, mask_id, color: paintColor, room_type: form.room_type });
    setIds([design_id]); setVersion((v) => v + 1);
  });

  async function dictate() {
    if (recording) return recording.stop();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setRecording(null);
        guard("Transcribing", async () => {
          const { text } = await api("/transcribe", "POST", fileForm(new Blob(chunks), "speech.webm"));
          setForm((f) => ({ ...f, description: `${f.description} ${text}`.trim().slice(0, 1000) }));
        });
      };
      rec.start(); setRecording(rec);
    } catch { setError("Microphone access was not granted."); }
  }

  if (!options) return <p className="text-muted">{error || "Loading…"}</p>;

  return (
    <div className="space-y-6">
      <h1 className="h1">AI Room Designer</h1>
      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <section className="min-w-0 space-y-4">
          <div className="card">
            {!image ? (
              <label className="grid min-h-72 cursor-pointer place-items-center rounded-2xl border-2 border-dashed border-line bg-lavender/50 p-8 text-center hover:border-brand"
                onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); upload(e.dataTransfer.files[0]); }}>
                <span><b className="text-brand">Upload a room photo</b><br /><span className="text-sm text-muted">Drop it here or click · JPG, PNG, WebP · up to 15 MB</span></span>
                <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => upload(e.target.files?.[0])} />
              </label>
            ) : (
              <>
                <div className="mb-3 flex flex-wrap justify-between gap-2">
                  <button className="btn-soft" disabled={!!busy} onClick={analyze}>✦ Analyse room</button>
                  <button className="btn-soft" disabled={!!busy} onClick={() => setImage(null)}>Change photo</button>
                </div>
                {needsMask
                  ? <MaskEditor ref={mask} imageId={image.id} width={image.width} height={image.height} items={analysis?.items ?? []} />
                  : <img src={imageUrl(image.id)} alt="Your room" className="w-full rounded-2xl" />}
              </>
            )}
          </div>
          {analysis && (
            <div className="card rise text-sm">
              <h2 className="mb-2 font-semibold">Room analysis</h2>
              <p><b>Structure:</b> {analysis.structure}</p>
              <p><b>Lighting:</b> {analysis.lighting}</p>
              <p><b>Items:</b> {analysis.items.map((i) => i.name).join(", ") || "none detected"}</p>
              <ul className="mt-2 list-disc pl-5">{analysis.suggestions.map((s, i) => <li key={i}>{s}</li>)}</ul>
            </div>
          )}
        </section>

        <aside className="card h-fit space-y-4">
          <div>
            <span className="label">Tool</span>
            <div className="flex flex-wrap gap-1.5">
              {options.tools.map((t: any) => <button key={t.id} className={form.tool === t.id ? "chip-on" : "chip"} onClick={() => set({ tool: t.id })}>{t.label}</button>)}
            </div>
          </div>
          <label className="block"><span className="label">Room type</span>
            <select className="input" value={form.room_type} onChange={(e) => set({ room_type: e.target.value })}>{options.rooms.map((r: string) => <option key={r}>{r}</option>)}</select></label>
          <label className="block"><span className="label">Style</span>
            <select className="input" value={form.style} onChange={(e) => set({ style: e.target.value })}>{options.styles.map((r: string) => <option key={r}>{r}</option>)}</select></label>
          <div>
            <span className="label">Colours</span>
            <div className="flex flex-wrap gap-1.5">
              {COLORS.map((c) => <button key={c} className={form.colors.includes(c) ? "chip-on" : "chip"}
                onClick={() => set({ colors: form.colors.includes(c) ? form.colors.filter((x) => x !== c) : [...form.colors, c].slice(-6) })}>{c}</button>)}
            </div>
          </div>
          <label className="block"><span className="label">Furniture style</span>
            <select className="input" value={form.furniture_style} onChange={(e) => set({ furniture_style: e.target.value })}>{FURNITURE.map((f) => <option key={f} value={f}>{f || "Match room style"}</option>)}</select></label>
          <label className="block"><span className="label">What should change?</span>
            <textarea className="input min-h-24" maxLength={1000} value={form.description} placeholder="e.g. a green velvet sofa and warmer light" onChange={(e) => set({ description: e.target.value })} /></label>
          {options.speech && <button className="btn-soft" onClick={dictate}>{recording ? "■ Stop recording" : "🎤 Dictate"}</button>}
          <label className="block"><span className="label">Variations: {form.count}</span>
            <input type="range" className="w-full accent-brand" min={1} max={4} value={form.count} onChange={(e) => set({ count: +e.target.value })} /></label>
          <details className="text-sm">
            <summary className="cursor-pointer font-medium text-brand">Advanced</summary>
            <div className="mt-3 space-y-3">
              <label className="block">Amount of change: {form.strength.toFixed(2)}
                <input type="range" className="w-full accent-brand" min={0.3} max={1} step={0.05} value={form.strength} onChange={(e) => set({ strength: +e.target.value })} /></label>
              <label className="block">Keep structure: {form.structure.toFixed(2)}
                <input type="range" className="w-full accent-brand" min={0} max={1} step={0.05} value={form.structure} onChange={(e) => set({ structure: +e.target.value })} /></label>
              <label className="flex gap-2"><input type="checkbox" checked={form.fast} disabled={!options.fast_available} onChange={(e) => set({ fast: e.target.checked })} />Fast mode (Lightning, 8 steps)</label>
              <label className="flex gap-2"><input type="checkbox" checked={form.low_memory} onChange={(e) => set({ low_memory: e.target.checked })} />Low memory (768 px)</label>
              <label className="block">Save into project
                <select className="input mt-1" value={form.project_id} onChange={(e) => set({ project_id: e.target.value })}>
                  <option value="">None</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
            </div>
          </details>
          {(form.tool === "walls" || form.tool === "floor" || form.tool === "ceiling") && (
            <div className="rounded-xl bg-lavender p-3">
              <span className="label">Exact paint (instant, no AI)</span>
              <div className="flex gap-2">
                <input type="color" value={paintColor} aria-label="Paint colour" onChange={(e) => setPaintColor(e.target.value)} className="h-10 w-14" />
                <button className="btn-soft" disabled={!image || !!busy} onClick={paint}>Apply paint</button>
              </div>
            </div>
          )}
          <button className="btn w-full" disabled={!image || !!busy} onClick={generate}>{busy ? `${busy}…` : "✦ Generate design"}</button>
          {job && <div className="rounded-xl bg-lavender p-3 text-sm">
            <p className="animate-pulse">{job.status === "queued" ? "Waiting in queue" : job.stage || "Working"}…</p>
            <button className="mt-1 text-brand underline" onClick={() => api(`/jobs/${job.id}/cancel`, "POST")}>Cancel</button>
          </div>}
          {error && <p className="error">{error}</p>}
        </aside>
      </div>
      {ids.length > 0 && <><h2 className="text-lg font-semibold">Results</h2><Gallery query={`?ids=${ids.join(",")}`} version={version} /></>}
    </div>
  );
}
