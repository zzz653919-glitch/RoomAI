"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import Gallery from "@/components/Gallery";
import { api, Design, Project } from "@/lib/api";

export default function Dashboard() {
  const [stats, setStats] = useState({ designs: 0, saved: 0, projects: 0 });
  const [info, setInfo] = useState<any>(null);
  useEffect(() => {
    Promise.all([api<Design[]>("/designs"), api<Project[]>("/projects")]).then(([d, p]) =>
      setStats({ designs: d.length, saved: d.filter((x) => x.saved).length, projects: p.length }));
    api("/options").then(setInfo);
  }, []);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="h1">Dashboard</h1>
        <Link className="btn" href="/designer">+ New design</Link>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {Object.entries(stats).map(([k, v]) => (
          <div key={k} className="card"><p className="label">{k}</p><p className="text-3xl font-bold">{v}</p></div>
        ))}
      </div>
      {info && (!info.services.ollama.ok || !info.services.comfyui.ok) && (
        <div className="error">
          Not running: {[!info.services.ollama.ok && "Ollama", !info.services.comfyui.ok && "ComfyUI"].filter(Boolean).join(" and ")}. Start it before generating (see README).
        </div>
      )}
      <h2 className="text-lg font-semibold">Recent designs</h2>
      <Gallery />
    </div>
  );
}
