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

// The saved verdict card of one version (gateway GET /ideas/{id}/versions/{v}/card). The
// verdict is M11's response; evidence and extras are what M3 and M9 attached.
export interface DimScore {
  dimension: Dimension; score: number | null; confidence: number; evidence_ids: string[];
  reason: string; features?: Record<string, unknown>;
}
export interface WhatIfOption {
  change: string; changes: { dimension: Dimension; from_score: number; to_score: number }[];
  total_raise: number; new_score: number; new_verdict: string; stable: boolean;
}
export interface VerdictData {
  verdict: "GO" | "PIVOT" | "NO-GO" | "INSUFFICIENT_EVIDENCE";
  stability: "STABLE" | "BORDERLINE" | null; score: number | null; confidence: number;
  gates: Record<string, "pass" | "fail">; gate_details: Record<string, string>;
  missing: string | null; scores: DimScore[]; abstained: Dimension[];
  weakest_dimension: Dimension | null; floor_breaches: Dimension[];
  what_would_make_go: WhatIfOption[]; what_would_make_go_note: string | null;
  thresholds: { T_go: number; T_no: number; floor: number };
  sensitivity: { runs: number; flipped: number; flips: { change: string; score: number | null; verdict: string }[] };
  versions: { engine: string; rubrics: string; profile_weights: string };
}
// The shared contract's EvidenceItem uses `evidence_id`; M3 also sends `id`. Read either.
export interface EvidenceRow { evidence_id?: string; id?: string; source: string; quote: string; url?: string | null }
export interface Card {
  verdict: VerdictData;
  evidence: EvidenceRow[];
  extras: {
    components?: { name: string; size: string }[] | null; effort_hours?: number | null;
    available_hours?: number | null; hours_margin?: number | null;
    risk_flags?: { flag: string; evidence_ids: string[]; note: string }[];
    duplicate_candidate?: { product_name: string; similarity: number; same_customer: boolean } | null;
  };
  idea?: { title?: string; summary?: string };
}
export interface Question { id: string; text: string; field?: string }
export interface Approval {
  id: string; action: string; reason?: string;
  estimate?: { pages?: number; tokens?: number; usd?: number };
  remaining?: { pages?: number; tokens?: number; usd?: number };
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

// Whether this browser has a session. The cookie is httpOnly, so the UI learns it from the
// gateway (GET /profile answers 401 without a session) and from log in / log out.
export const SESSION_EVENT = "session-change";
export const setSignedIn = (v: boolean) =>
  window.dispatchEvent(new CustomEvent(SESSION_EVENT, { detail: v }));
export async function probeSession(): Promise<boolean> {
  try {
    await call("/profile");
    return true;
  } catch (err) {
    return !(err instanceof ApiError && err.status === 401); // 404 = signed in, no profile yet
  }
}

export const api = {
  register: (email: string, password: string) => post<{ user_id: string }>("/auth/register", { email, password }),
  login: (email: string, password: string) =>
    post<{ status: string }>("/auth/login", { email, password }).then((r) => (setSignedIn(true), r)),
  logout: () => post<void>("/auth/logout").finally(() => setSignedIn(false)),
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
  card: (ideaId: string, version: number) =>
    call<Card>(`/ideas/${encodeURIComponent(ideaId)}/versions/${version}/card`),
  versions: (ideaId: string) => call<VersionRow[]>(`/ideas/${encodeURIComponent(ideaId)}/versions`),
  compare: (a: string, b: string) =>
    call<{ a: CompareSide; b: CompareSide }>(`/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
  eventsUrl: (id: string) => `${apiBase()}/runs/${encodeURIComponent(id)}/events`,
};
