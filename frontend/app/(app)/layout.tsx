"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, User } from "@/lib/api";

const NAV = [
  ["/dashboard", "Dashboard"], ["/designer", "Room Designer"], ["/history", "History"],
  ["/projects", "Saved projects"], ["/settings", "Settings"],
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [user, setUser] = useState<User | null>(null);
  useEffect(() => { api<User>("/auth/me").then(setUser).catch(() => window.location.assign("/login")); }, []);
  if (!user) return <p className="p-10 text-muted">Loading…</p>;
  const nav = user.is_admin ? [...NAV, ["/admin", "Admin"]] : NAV;
  return (
    <div className="min-h-screen md:flex">
      <aside className="border-b border-line bg-lavender/60 p-4 md:sticky md:top-0 md:h-screen md:w-60 md:shrink-0 md:border-r md:border-b-0">
        <Link href="/" className="text-xl font-bold text-brand">◆ Atelier</Link>
        <nav className="mt-4 flex gap-1 overflow-x-auto md:mt-8 md:flex-col">
          {nav.map(([href, label]) => (
            <Link key={href} href={href}
              className={`rounded-xl px-3 py-2 text-sm font-medium whitespace-nowrap ${path === href ? "bg-brand text-white" : "hover:bg-white"}`}>
              {label}
            </Link>
          ))}
        </nav>
        <div className="mt-4 text-sm text-muted md:absolute md:bottom-4">
          {user.name} ·{" "}
          <button className="text-brand underline" onClick={() => api("/auth/logout", "POST").then(() => window.location.assign("/"))}>Sign out</button>
        </div>
      </aside>
      <main className="mx-auto w-full max-w-7xl min-w-0 p-4 md:p-8">{children}</main>
    </div>
  );
}
