"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import DesignCard from "./DesignCard";
import { api, Design, Project } from "@/lib/api";

export default function Gallery({ query = "", version = 0, empty = "No designs yet." }: { query?: string; version?: number; empty?: string }) {
  const [designs, setDesigns] = useState<Design[] | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const load = useCallback(() => {
    api<Design[]>(`/designs${query}`).then(setDesigns).catch(() => setDesigns([]));
    api<Project[]>("/projects").then(setProjects).catch(() => {});
  }, [query]);
  useEffect(load, [load, version]);

  if (!designs) return <p className="text-muted">Loading…</p>;
  if (!designs.length) return <div className="card text-center text-muted">{empty} <Link className="font-semibold text-brand" href="/designer">Design a room →</Link></div>;
  return (
    <div className="grid gap-5 sm:grid-cols-2 2xl:grid-cols-3">
      {designs.map((d) => <DesignCard key={d.id} design={d} projects={projects} onChange={load} />)}
    </div>
  );
}
