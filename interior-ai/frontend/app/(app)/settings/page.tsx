"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function Settings() {
  const [info, setInfo] = useState<any>(null);
  const [message, setMessage] = useState("");
  useEffect(() => { api("/options").then(setInfo); }, []);
  async function change(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    try { await api("/auth/password", "POST", Object.fromEntries(new FormData(form))); setMessage("Password changed."); form.reset(); }
    catch (err) { setMessage((err as Error).message); }
  }
  const hw = info?.hardware;
  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="h1">Settings</h1>
      {hw && (
        <div className="card space-y-1 text-sm">
          <h2 className="mb-2 font-semibold">This computer</h2>
          <p>{hw.system} {hw.machine}{hw.apple_silicon && " · Apple Silicon"}</p>
          <p>Memory: {hw.ram_gb || "unknown"} GB · Free disk: {hw.disk_free_gb} GB</p>
          <p>Ollama: {info.services.ollama.ok ? "running" : "not running"}</p>
          <p>ComfyUI: {info.services.comfyui.ok ? `running (${info.services.comfyui.devices.join(", ")})` : "not running"}</p>
          {info.services.comfyui.devices?.every((d: string) => d === "cpu") && <p className="text-amber-700">ComfyUI is using the CPU only. Image generation will be very slow.</p>}
          {hw.recommend_fast && <p className="text-muted">Tip: use Fast mode, and close other heavy apps while generating.</p>}
        </div>
      )}
      <form className="card space-y-3" onSubmit={change}>
        <h2 className="font-semibold">Change password</h2>
        <input className="input" type="password" name="current" placeholder="Current password" required />
        <input className="input" type="password" name="new" placeholder="New password (8+ characters)" minLength={8} required />
        <button className="btn">Update</button>
        {message && <p className="text-sm text-muted">{message}</p>}
      </form>
    </div>
  );
}
