# M1 Web UI and API Gateway — Design

Status: DRAFT v1 (2026-12-01) · Sources: D§2 (U1–U10), D§4 M1, G§3, G§12 · System: `../../01-SYSTEM-DESIGN.md`
Owners: gateway **Member 1** (`Nu-AbdulRehman`); UI shell pages Member 1, run/verdict screens **Member 2** (`MTH99910`).

## 1. Purpose
The only entrance to the system. The browser talks to the gateway and nothing else. The
gateway authenticates, validates, rate-limits, owns the app data (M2 layering lives inside
it), forwards work to the orchestrator (M3) and streams run progress back.

## 2. Responsibilities
- Accounts and login (U1); profile read/update with a version counter (U1).
- Start Discover / Validate runs and return a `run_id` (U2, U5).
- Live progress stream per run: current agent, tool calls, spend (U3).
- Relay answers to clarifying questions and approve/decline of expensive steps (U4, U5).
- Challenge a claim (U8), apply a what-if to create version n+1 (U7).
- History, versions and compare (U9); verdict cards including INSUFFICIENT EVIDENCE (U6, U10).
- Rate limits, input validation, `/metrics`, `/health`, `/ready`.

Not responsible for: running agents (M3), computing verdicts (M11), any model call.

## 3. Public API (G§3)
| Method | Path | Body / query | Response |
|---|---|---|---|
| POST | `/auth/register` | `{email, password}` | `201 {user_id}` |
| POST | `/auth/login` | `{email, password}` | `200`, sets httpOnly `session` cookie (JWT, 24 h) |
| POST | `/auth/logout` | – | `204` |
| GET / PUT | `/profile` | StudentProfile (G§2.1) | profile + `version` |
| POST | `/discover` | `{niche?: str, count?: int≤10}` | `202 {run_id}` |
| POST | `/validate` | `{idea_text?: str ≤ 2000, idea_id?: str}` | `202 {run_id, idea_id}` |
| GET | `/runs/{id}` | – | `{state, kind, result?, pending_question?, pending_approval?, spent}` |
| GET | `/runs/{id}/events` | SSE | `event: step|tool|cost|question|approval|done|error` |
| POST | `/runs/{id}/answer` | `{question_id, answer}` | `202` |
| POST | `/runs/{id}/approve` | `{approval_id, decision: approve|decline}` | `202` |
| POST | `/ideas/{id}/challenge` | `{version, dimension, claim_index}` | `202 {run_id}` |
| POST | `/ideas/{id}/whatif` | `{version, change_index}` | `202 {run_id, new_version}` |
| GET | `/ideas` | `?page` | list with latest verdict |
| GET | `/ideas/{id}/versions` | – | versions with verdicts |
| GET | `/compare` | `?a=idea:ver&b=idea:ver` | six dimensions side by side |
| GET | `/metrics` | – | Prometheus text |

Errors: JSON `{error: code, message}`; never a stack trace. 401 unauthenticated, 403 not
owner, 404, 409 wrong run state, 422 validation, 429 rate limited (with `Retry-After`).

## 4. Internal calls
- M3 orchestrator: `POST /runs`, `/runs/{id}/answer`, `/approve`, `/ideas/{id}/challenge`, `/whatif`.
- M12 critic: `POST /input-rail` on every free-text idea before a run starts.
- Redis: `XREAD BLOCK` on `run:{id}:events` for SSE; rate-limit buckets; cache lookups.
- Postgres `app` database through M2 repositories.

## 5. Gateway structure
```
services/gateway/src/
  routes/        auth.py profile.py runs.py ideas.py compare.py metrics.py
  services/      auth_service.py profile_service.py run_service.py idea_service.py
  repositories/  (M2) users.py profiles.py ideas.py versions.py verdicts.py approvals.py
  clients/       orchestrator.py critic.py
  middleware/    rate_limit.py request_id.py auth.py
  schemas.py     (imports libs/contracts)
  config.py
```

## 6. UI design
React + Vite + TypeScript, React Query for fetching, EventSource for SSE, Tailwind optional.
`/config.js` is generated at container start from `API_BASE_URL`, so no address is baked
into the image (D§4 M1, G§12).

| Screen | Story | Key elements |
|---|---|---|
| Login / Register | U1 | email, password, errors |
| Profile | U1 | skills (tags), hours/week, weeks, team size, compute, goal, interests; "saved, version N" |
| Discover | U2 | niche (optional), Start; ranked list: idea, verdict chip, one-line reason, open card |
| Validate | U5 | idea text, Start; clarifying question panel (only when asked) |
| Live run panel | U3 | timeline of steps (agent, tool, latency), running cost vs budget, cache-hit badges |
| Approval modal | U4 | "This deep search costs ~N pages / $X. Approve / Decline" |
| Verdict card | U6, U10 | verdict + stability badge, four gates (pass/fail + reason), six scores with confidence bars and evidence links (source, quote), weights, total score, confidence; INSUFFICIENT EVIDENCE shows what was missing |
| Challenge | U8 | button per claim → result "defended" or "removed", updated score |
| What would make this GO | U7 | list of changes with predicted score; Apply → version 2 card |
| History / Compare | U9 | ideas with versions; pick two → six-dimension table |

## 7. Security
argon2id hashes; JWT in httpOnly, SameSite=Lax cookie; CORS limited to the UI origin;
Pydantic max lengths on all inputs; free text passes M12 input rail; per-user and per-IP
token buckets (stricter on `/discover`, `/validate`); ownership check on every idea/run.

## 8. Observability
Metrics: `http_requests_total{route,status}`, `http_request_seconds{route}`,
`rate_limited_total{route}`, `cache_hits_total{cache}`. Logs JSON with `request_id`, `run_id`.

## 9. Kubernetes
Deployment `gateway` (HPA on CPU, min 1 / max 3 dev, 1–2 demo), Deployment `ui` (nginx,
non-root, port 8080), one Ingress: `/` → ui, `/api` → gateway. Probes: `/health`;
gateway `/ready` checks Postgres + Redis + orchestrator reachable.

## 10. Config
`JWT_SECRET` (Secret), `DATABASE_URL` (Secret), `REDIS_URL`, `ORCHESTRATOR_URL`,
`CRITIC_URL`, `RATE_LIMITS` (ConfigMap), `API_BASE_URL` (ui).

## 11. Failure modes
| Failure | Behaviour |
|---|---|
| Orchestrator down | `/ready` fails; POST run → 503 with message, nothing half-written |
| Redis down | SSE falls back to polling `/runs/{id}` every 2 s; rate limit fails closed for run starts |
| SSE disconnect | EventSource reconnects with `Last-Event-ID`; stream resumes from Redis Stream id |
| Input rail blocks text | 422 with the reason; no run created |
