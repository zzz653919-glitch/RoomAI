"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";

export default function Login() {
  const [register, setRegister] = useState(false);
  const [error, setError] = useState("");
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    try {
      await api(`/auth/${register ? "register" : "login"}`, "POST", Object.fromEntries(new FormData(e.currentTarget)));
      window.location.assign("/dashboard");
    } catch (err) { setError((err as Error).message); }
  }
  return (
    <div className="grid min-h-screen place-items-center bg-lavender p-4">
      <form onSubmit={submit} className="card rise w-full max-w-sm space-y-3 !p-7">
        <Link href="/" className="text-xl font-bold text-brand">◆ Atelier</Link>
        <h1 className="h1">{register ? "Create account" : "Welcome back"}</h1>
        <p className="text-sm text-muted">Accounts live only in your local database. The first account becomes the admin.</p>
        {register && <input className="input" name="name" placeholder="Name" />}
        <input className="input" name="email" type="email" placeholder="Email" required />
        <input className="input" name="password" type="password" placeholder="Password (8+ characters)" minLength={8} required />
        {error && <p className="error">{error}</p>}
        <button className="btn w-full">{register ? "Create account" : "Sign in"}</button>
        <button type="button" className="w-full text-sm text-brand" onClick={() => setRegister(!register)}>
          {register ? "I already have an account" : "Create a new account"}
        </button>
      </form>
    </div>
  );
}
