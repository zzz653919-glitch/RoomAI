export type User = { id: string; email: string; name: string; is_admin: boolean };
export type Plan = {
  summary: string; positive: string; source: string;
  palette: string[]; furniture: string[]; arrangement: string[];
};
export type Design = {
  id: string; source_id: string; result_id: string; project_id: string | null;
  saved: boolean; created_at: number;
  settings: { tool: string; style: string; room_type: string; seed?: number; plan?: Plan; enhanced?: boolean; [k: string]: unknown };
};
export type Job = { id: string; status: "queued" | "running" | "done" | "failed" | "cancelled"; stage: string; error: string; result: any };
export type Project = { id: string; name: string; designs: number };

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  const res = await fetch(`/api${path}`, {
    method,
    headers: body && !form ? { "Content-Type": "application/json" } : undefined,
    body: form ? body : body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => null);
  if (res.status === 401 && !path.startsWith("/auth/")) window.location.assign("/login");
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : `Request failed (${res.status}). Is the backend running?`);
  return data as T;
}

export function fileForm(file: Blob, name = "upload.png") {
  const form = new FormData();
  form.append("file", file, name);
  return form;
}

export const imageUrl = (id: string) => `/api/images/${id}`;

export async function waitForJob(jobId: string, onUpdate: (job: Job) => void): Promise<Job> {
  for (;;) {
    const job = await api<Job>(`/jobs/${jobId}`);
    onUpdate(job);
    if (job.status === "done" || job.status === "cancelled") return job;
    if (job.status === "failed") throw new Error(job.error);
    await new Promise((r) => setTimeout(r, 1000));
  }
}
