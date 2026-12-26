"use client";
import { useEffect, useState } from "react";
import Gallery from "@/components/Gallery";
import { api, Project } from "@/lib/api";

export default function Projects() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selected, setSelected] = useState("");
  const [name, setName] = useState("");
  const load = () => api<Project[]>("/projects").then(setProjects);
  useEffect(() => { load(); }, []);
  return (
    <div className="space-y-6">
      <h1 className="h1">Saved projects</h1>
      <form className="flex max-w-md gap-2" onSubmit={async (e) => { e.preventDefault(); if (name.trim()) { await api("/projects", "POST", { name }); setName(""); load(); } }}>
        <input className="input" placeholder="New project name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn">Create</button>
      </form>
      <div className="flex flex-wrap gap-2">
        <button className={selected === "" ? "chip-on" : "chip"} onClick={() => setSelected("")}>All saved</button>
        {projects.map((p) => <button key={p.id} className={selected === p.id ? "chip-on" : "chip"} onClick={() => setSelected(p.id)}>{p.name} ({p.designs})</button>)}
        {selected && <button className="chip !text-red-600" onClick={async () => { if (confirm("Delete project? Designs are kept.")) { await api(`/projects/${selected}`, "DELETE"); setSelected(""); load(); } }}>Delete project</button>}
      </div>
      <Gallery key={selected} query={selected ? `?project_id=${selected}` : "?saved=1"} empty="Nothing saved here yet." />
    </div>
  );
}
