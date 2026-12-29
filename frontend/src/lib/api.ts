/// <reference types="vite/client" />

const BASE = (import.meta.env?.VITE_API_BASE as string | undefined) || "/api";
let apiKey: string | null = null;

export function setApiKey(key: string | null) {
  apiKey = key;
}

export type JobStatus =
  | "QUEUED" | "DOWNLOADING" | "PREPROCESSING" | "TRANSCRIBING" | "ANALYZING"
  | "RANKING" | "GENERATING" | "RENDERING" | "QUALITY_CHECK" | "COMPLETED"
  | "FAILED" | "CANCELLED";

export interface Project {
  id: string;
  name: string;
  source_url?: string | null;
  source_path?: string | null;
  source_duration?: number | null;
  source_width?: number | null;
  source_height?: number | null;
  source_fps?: number | null;
  status: string;
  created_at: string;
}

export interface Candidate {
  id: string;
  project_id: string;
  start_time: number;
  end_time: number;
  duration: number;
  score: number;
  rank: number;
  title?: string | null;
  hook?: string | null;
  alternate_hooks?: string[];
  explanation?: string | null;
  transcript_excerpt?: string | null;
  topic?: string | null;
  tone?: string | null;
  thumbnail_path?: string | null;
  rejected: boolean;
  selected: boolean;
  factor_scores?: Record<string, number> | null;
  overlap_group?: string | null;
}

export interface Clip {
  id: string;
  project_id: string;
  candidate_id?: string | null;
  start_time: number;
  end_time: number;
  duration: number;
  width: number;
  height: number;
  fps: number;
  output_path?: string | null;
  status: string;
  error?: string | null;
  settings?: Record<string, any> | null;
}

export interface Job {
  result?: {clip_id?:string} | null;
  id: string;
  project_id?: string | null;
  type: string;
  status: JobStatus;
  progress: number;
  total: number;
  message?: string | null;
  error?: string | null;
  created_at: string;
}

async function request<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(opts.headers as Record<string, string>),
  };
  if (apiKey) headers["x-api-key"] = apiKey;
  const res = await fetch(`${BASE}${path}`, {
    headers,
    ...opts,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(text || `Request failed ${res.status}`);
  }
  if (res.status === 204) return null as any;
  return res.json();
}

export const api = {
  listProjects: () => request<Project[]>("/projects"),
  createProjectForm: (fd: FormData) =>
    fetch(`${BASE}/projects`, { method: "POST", body: fd }).then(async (r) => {
      if (!r.ok) throw new Error(await r.text());
      return r.json() as Promise<{ id: string; status: string; job_id?: string }>;
    }),
  getProject: (id: string) => request<Project>(`/projects/${id}`),
  systemStatus: () => request<any>("/system/status"),
  startAnalysis: (id: string, body?: any) =>
    request<{ job_id: string; status: string }>(`/projects/${id}/analyze`, {
      method: "POST",
      body: JSON.stringify(body || {}),
    }),
  listCandidates: (id: string) => request<Candidate[]>(`/projects/${id}/candidates`),
  updateCandidate: (projectId: string, candidateId: string, body: any) =>
    request<Candidate>(`/projects/${projectId}/candidates/${candidateId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  createClip: (body: any) => request<{ clip_id: string; job_id: string }>("/clips", { method: "POST", body: JSON.stringify(body) }),
  batchClips: (body: any) => request<any>("/clips/batch", { method: "POST", body: JSON.stringify(body) }),
  listClips: (project_id?: string) =>
    request<Clip[]>(`/clips${project_id ? `?project_id=${project_id}` : ""}`),
  getClip: (id: string) => request<Clip>(`/clips/${id}`),
  updateClip: (id: string, body: any) =>
    request<Clip>(`/clips/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  rerenderClip: (id: string) =>
    request<{ clip_id: string; job_id: string; status: string }>(`/clips/${id}/rerender`, { method: "POST" }),
  listJobs: (project_id?: string) =>
    request<Job[]>(`/jobs${project_id ? `?project_id=${project_id}` : ""}`),
  cancelJob: (id: string) => request(`/jobs/${id}/cancel`, { method: "POST" }),
  saveWordTranscript: (projectId: string, words: any[]) =>
    request<{ ok: boolean; saved: number; path: string }>(
      `/projects/${projectId}/transcripts/words`,
      { method: "POST", body: JSON.stringify(words) }
    ),
  providers: () => request<any>("/settings/providers"),
  usage: () => request<any[]>("/settings/usage"),
};
