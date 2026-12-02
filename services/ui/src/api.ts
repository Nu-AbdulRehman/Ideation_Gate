// Typed client for the M1 gateway (G§3). The browser talks to the gateway only (G§12).
// Shapes mirror services/gateway/src/gateway/{schemas.py,routes/*.py}.

declare global {
  interface Window {
    APP_CONFIG?: { apiBase?: string };
  }
}

export const apiBase = () => (window.APP_CONFIG?.apiBase ?? "/api").replace(/\/$/, "");

export type Dimension =
  | "demand_pain" | "competition" | "differentiation" | "feasibility" | "risk" | "learning";
export const DIMENSIONS: Dimension[] = [
  "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning",
];

export interface Profile {
  user_id?: string;
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: "laptop" | "free_gpu" | "paid";
  goal: "startup" | "portfolio" | "course_project";
  interests: string[];
  version?: number;
}

export interface Run {
  run_id: string;
  kind: string;
  state: string;
  idea_id: string | null;
  version: number | null;
  result: unknown;
  pending_question: unknown;
  pending_approval: unknown;
  spent: Record<string, number> | null;
  cache_hit: boolean;
}

export interface IdeaRow {
  id: string;
  title: string;
  source: string;
  created_at: string;
  verdict_version: number | null;
  verdict: string | null;
  stability: string | null;
  score: number | null;
}

export interface VersionRow {
  version: number;
  text: string;
  parent_version: number | null;
  created_at: string;
  verdict: string | null;
  stability: string | null;
  score: number | null;
  confidence: number | null;
}

export interface CompareSide {
  idea_id: string;
  version: number;
  scores: Partial<Record<Dimension, { score: number | null; confidence: number }>>;
}

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(apiBase() + path, {
    credentials: "include", // httpOnly session cookie set by /auth/login
    headers: init.body ? { "Content-Type": "application/json" } : undefined,
    ...init,
  });
  if (!res.ok) {
    // Gateway errors are {error, message}; validation errors add `detail`.
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body.error ?? String(res.status),
      body.message ?? body.detail?.[0]?.msg ?? res.statusText);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const post = <T>(path: string, body?: unknown) =>
  call<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  register: (email: string, password: string) => post<{ user_id: string }>("/auth/register", { email, password }),
  login: (email: string, password: string) => post<{ status: string }>("/auth/login", { email, password }),
  logout: () => post<void>("/auth/logout"),
  getProfile: () => call<Profile>("/profile"),
  putProfile: (p: Profile) => call<Profile>("/profile", { method: "PUT", body: JSON.stringify(p) }),
  discover: (niche: string | null, count: number) =>
    post<{ run_id: string }>("/discover", { niche: niche || null, count }),
  // Member 2's screens (Validate, clarify, approval, challenge, what-if) use these:
  validate: (idea_text: string) => post<{ run_id: string; idea_id: string }>("/validate", { idea_text }),
  run: (id: string) => call<Run>(`/runs/${encodeURIComponent(id)}`),
  answer: (id: string, question_id: string, answer: string) =>
    post(`/runs/${encodeURIComponent(id)}/answer`, { question_id, answer }),
  approve: (id: string, approval_id: string, decision: "approve" | "decline") =>
    post(`/runs/${encodeURIComponent(id)}/approve`, { approval_id, decision }),
  challenge: (ideaId: string, version: number, dimension: Dimension, claim_index: number) =>
    post<{ run_id: string }>(`/ideas/${encodeURIComponent(ideaId)}/challenge`, { version, dimension, claim_index }),
  whatif: (ideaId: string, version: number, change_index: number) =>
    post<{ run_id: string; new_version: number }>(`/ideas/${encodeURIComponent(ideaId)}/whatif`, { version, change_index }),
  ideas: (page = 1) => call<IdeaRow[]>(`/ideas?page=${page}`),
  versions: (ideaId: string) => call<VersionRow[]>(`/ideas/${encodeURIComponent(ideaId)}/versions`),
  compare: (a: string, b: string) =>
    call<{ a: CompareSide; b: CompareSide }>(`/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
  eventsUrl: (id: string) => `${apiBase()}/runs/${encodeURIComponent(id)}/events`,
};
