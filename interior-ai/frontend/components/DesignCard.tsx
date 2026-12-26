"use client";
import { useState } from "react";
import Compare from "./Compare";
import { api, Design, imageUrl, Project, waitForJob } from "@/lib/api";

export default function DesignCard({ design, projects, onChange }: { design: Design; projects: Project[]; onChange: () => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const { plan } = design.settings;

  async function act(label: string, fn: () => Promise<unknown>) {
    setBusy(label); setError("");
    try { await fn(); onChange(); } catch (e) { setError((e as Error).message); }
    setBusy("");
  }

  return (
    <article className="card rise !p-3">
      {open ? <Compare before={imageUrl(design.source_id)} after={imageUrl(design.result_id)} /> : (
        <button className="block w-full" onClick={() => setOpen(true)}>
          <img src={imageUrl(design.result_id)} alt={`${design.settings.style} design`} className="w-full rounded-2xl" />
        </button>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-semibold">{design.settings.style} · {design.settings.room_type}</p>
          <p className="text-xs text-muted">
            {new Date(design.created_at * 1000).toLocaleString()}
            {design.settings.seed !== undefined && ` · seed ${design.settings.seed}`}
            {design.settings.enhanced && " · enhanced"}
          </p>
        </div>
        <button className="btn-soft" onClick={() => setOpen(!open)}>{open ? "Close" : "Compare"}</button>
      </div>
      {open && plan && (
        <div className="mt-3 space-y-2 rounded-xl bg-lavender p-3 text-sm">
          <p>{plan.summary}</p>
          <div className="flex gap-1">{plan.palette.map((c) => <span key={c} title={c} className="h-6 w-6 rounded-full border border-white" style={{ background: c }} />)}</div>
          {plan.furniture.length > 0 && <p><b>Furniture:</b> {plan.furniture.join("; ")}</p>}
          {plan.arrangement.length > 0 && <p><b>Arrangement:</b> {plan.arrangement.join("; ")}</p>}
          <p className="text-xs text-muted">Planned by: {plan.source}</p>
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <a className="btn-soft" href={`${imageUrl(design.result_id)}?download=1`} download>Download</a>
        <button className="btn-soft" disabled={!!busy} onClick={() => act("save", () => api(`/designs/${design.id}`, "PATCH", { saved: !design.saved, project_id: design.project_id }))}>
          {design.saved ? "★ Saved" : "☆ Save"}
        </button>
        <button className="btn-soft" disabled={!!busy} onClick={() => act("enhance", async () => {
          const { job_id } = await api(`/designs/${design.id}/enhance`, "POST");
          await waitForJob(job_id, () => {});
        })}>{busy === "enhance" ? "Enhancing…" : "Enhance"}</button>
        <select className="input !w-auto !py-1.5" aria-label="Project" value={design.project_id ?? ""}
          onChange={(e) => act("move", () => api(`/designs/${design.id}`, "PATCH", { saved: true, project_id: e.target.value || null }))}>
          <option value="">No project</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <button className="btn-soft !text-red-600" disabled={!!busy} onClick={() => confirm("Delete this design?") && act("delete", () => api(`/designs/${design.id}`, "DELETE"))}>Delete</button>
      </div>
      {error && <p className="error mt-3">{error}</p>}
    </article>
  );
}
