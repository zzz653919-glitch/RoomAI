"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

const gb = (b: number) => (b >= 1e9 ? `${(b / 1024 ** 3).toFixed(2)} GB` : `${Math.round(b / 1024 ** 2)} MB`);
const TABS = ["Overview", "Models", "Users", "Error logs", "App settings"] as const;

export default function Admin() {
  const [tab, setTab] = useState<(typeof TABS)[number]>("Overview");
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");
  const path = { Overview: "overview", Models: "models", Users: "users", "Error logs": "logs", "App settings": "settings" }[tab];
  const load = useCallback(() => {
    api(`/admin/${path}`).then((d) => setData({ path, d })).catch((e) => setError(e.message));
  }, [path]);
  useEffect(() => { setError(""); load(); }, [load]);
  useEffect(() => {
    if (tab !== "Models") return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [tab, load]);

  const run = (p: Promise<unknown>) => p.then(load).catch((e) => setError(e.message));
  async function download(m: any) {
    try {
      const s = await api(`/admin/models/${m.id}/size`);
      const ok = confirm(`Download ${m.name}?\n\nSize: ${s.exact ? "" : "about "}${gb(s.size_bytes)}\nFree disk: ${s.disk_free_gb} GB\nLicense: ${m.license}`);
      if (ok) await run(api(`/admin/models/${m.id}/download`, "POST", { confirm: true }));
    } catch (e) { setError((e as Error).message); }
  }
  const d = data?.path === path ? data.d : null;

  return (
    <div className="space-y-6">
      <h1 className="h1">Admin</h1>
      <div className="flex flex-wrap gap-2">{TABS.map((t) => <button key={t} className={tab === t ? "chip-on" : "chip"} onClick={() => setTab(t)}>{t}</button>)}</div>
      {error && <p className="error">{error}</p>}

      {d && tab === "Overview" && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[["Users", d.users], ["Designs", d.designs], ["Generations (24h)", d.last_24h], ["Failed jobs", d.jobs.failed ?? 0],
            ["Stored images", `${d.storage.images} · ${gb(d.storage.bytes)}`], ["Free disk", gb(d.storage.disk_free)],
            ["Ollama", d.services.ollama.ok ? "Running" : "Offline"], ["ComfyUI", d.services.comfyui.ok ? "Running" : "Offline"]].map(([k, v]) => (
            <div key={k} className="card"><p className="label">{k}</p><p className="text-2xl font-bold">{v}</p></div>
          ))}
        </div>
      )}

      {d && tab === "Models" && (
        <div className="grid gap-4 lg:grid-cols-2">
          {d.map((m: any) => (
            <div key={m.id} className="card space-y-2 text-sm">
              <div className="flex justify-between gap-2">
                <h2 className="font-semibold">{m.name}</h2>
                <span className={`h-fit rounded-full px-2.5 py-0.5 text-xs ${m.installed ? "bg-green-100 text-green-800" : "bg-lavender text-brand"}`}>{m.installed ? "Installed" : m.required ? "Required" : "Optional"}</span>
              </div>
              <p className="text-muted">{m.note}</p>
              <p>{gb(m.size_bytes)} · needs {m.ram_gb} GB memory {m.compatible ? "✓ compatible" : "⚠ this computer has less"}</p>
              <p className="text-xs text-muted">License: {m.license}</p>
              {m.download?.state === "downloading" && (
                <div>
                  <div className="h-2 overflow-hidden rounded-full bg-lavender"><div className="h-full bg-brand transition-all" style={{ width: `${(100 * m.download.done) / m.download.total}%` }} /></div>
                  <p className="text-xs text-muted">{gb(m.download.done)} of {gb(m.download.total)}</p>
                </div>
              )}
              {m.download?.state === "error" && <p className="error">{m.download.error}</p>}
              <div className="flex gap-2">
                {!m.installed && <button className="btn" disabled={m.download?.state === "downloading"} onClick={() => download(m)}>Download…</button>}
                <button className="btn-soft" onClick={() => run(api(`/admin/models/${m.id}`, "PATCH", { enabled: !m.enabled }))}>{m.enabled ? "Disable" : "Enable"}</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {d && tab === "Users" && (
        <div className="card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead><tr className="text-muted"><th className="py-2">Name</th><th>Email</th><th>Role</th><th /></tr></thead>
            <tbody>{d.map((u: any) => (
              <tr key={u.id} className="border-t border-line">
                <td className="py-2">{u.name}</td><td>{u.email}</td><td>{u.is_admin ? "Admin" : "User"}{u.disabled ? " (disabled)" : ""}</td>
                <td className="space-x-2 text-right whitespace-nowrap">
                  <button className="btn-soft" onClick={() => run(api(`/admin/users/${u.id}`, "PATCH", { is_admin: !u.is_admin, disabled: !!u.disabled }))}>{u.is_admin ? "Make user" : "Make admin"}</button>
                  <button className="btn-soft" onClick={() => run(api(`/admin/users/${u.id}`, "PATCH", { is_admin: !!u.is_admin, disabled: !u.disabled }))}>{u.disabled ? "Enable" : "Disable"}</button>
                </td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}

      {d && tab === "Error logs" && (
        <div className="card space-y-1 font-mono text-xs">
          {d.length === 0 && <p>No entries.</p>}
          {d.map((l: any) => <p key={l.id} className={l.level === "error" ? "text-red-700" : ""}>{new Date(l.created_at * 1000).toLocaleString()} [{l.level}] {l.message}</p>)}
        </div>
      )}

      {d && tab === "App settings" && (
        <form className="card max-w-xl space-y-3 text-sm" onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          run(api("/admin/settings", "PUT", { allow_registration: f.has("allow"), unload_between_models: f.has("unload"), llm_id: f.get("llm"), comfyui_dir: f.get("dir") }));
        }}>
          <label className="flex gap-2"><input type="checkbox" name="allow" defaultChecked={d.allow_registration} />Allow new accounts</label>
          <label className="flex gap-2"><input type="checkbox" name="unload" defaultChecked={d.unload_between_models} />Unload models between steps (recommended for 16 GB)</label>
          <label className="block">Language model
            <select className="input mt-1" name="llm" defaultValue={d.llm_id}><option value="qwen3.5-4b">Qwen3.5 4B</option><option value="qwen3.5-2b">Qwen3.5 2B</option></select></label>
          <label className="block">ComfyUI folder<input className="input mt-1" name="dir" defaultValue={d.comfyui_dir} /></label>
          <button className="btn">Save</button>
        </form>
      )}
    </div>
  );
}
