# M2 Profile, Session and Cache — Design

Status: DRAFT v1 · Sources: D§4 M2, G§2 Figure 1, G§12 · Owner: **Member 1** (`Nu-AbdulRehman`)

## 1. Purpose
Durable application state (users, profiles, ideas, versions, verdicts, runs, approvals,
conversations) in Postgres, and caches (verdicts, retrieval, scorer results, fetches) in
Redis, with keys that can never serve an answer computed under old rules.

## 2. Placement (decision record)
The routes → services → repositories layering (Assignment 1) lives inside the **gateway**
image, which is the only writer of user-facing app data. The orchestrator owns `runs` and
`run_steps` through its own small repository. Postgres and Redis run as their own pods
(StatefulSet + PVC). Rejected: a separate `profile` service (one more hop and image, no
requirement gained).

## 3. Schema (`app` database, Alembic)
| Table | Columns (key ones) |
|---|---|
| users | id uuid pk, email unique, pw_hash, created_at |
| profiles | user_id pk fk, version int, skills text[], hours_per_week int, weeks_available int, team_size int, compute enum, goal enum, interests text[], updated_at |
| ideas | id pk, user_id fk, title, source enum(own, generated), created_at |
| idea_versions | idea_id fk, version int, text, structured jsonb, parent_version, change_applied jsonb, created_at; pk(idea_id, version) |
| runs | id pk, user_id, kind enum(validate, discover, challenge, whatif), idea_id, version, state, budget jsonb, spent jsonb, profile_version, created_at, finished_at |
| run_steps | run_id, step_id, state, agent, status, started_at, ended_at |
| verdicts | id pk, idea_id, version, run_id, verdict, stability, score, confidence, gates jsonb, weights jsonb, thresholds jsonb, what_would_make_go jsonb, sensitivity jsonb, versions jsonb, created_at |
| dimension_scores | verdict_id fk, dimension, score, confidence, evidence_ids text[], features jsonb, reason, rubric_version, model |
| approvals | id, run_id, action, estimate jsonb, decision, decided_at |
| conversations | idea_id, turns jsonb |
| traces_index | run_id, cost_usd, latency_ms, status, n_steps, fallbacks (written by M13) |

Indexes: `ideas(user_id)`, `verdicts(idea_id, version)`, `runs(user_id, created_at)`.

## 4. Cache design (Redis)
| Key | Value | TTL |
|---|---|---|
| `verdict:{idea}:{ver}:{profile_ver}:{rubric_set}:{weights_ver}:{engine_ver}` | Verdict JSON | 7 d |
| `score:{dimension}:{sha(idea_text+evidence_ids)}:{rubric_ver}:{model}` | DimensionScore | 7 d |
| `search:{sha(query+filters)}:{index_ver}` | evidence list | 1 d |
| `fetch:{sha(url)}` (M5) | sanitised body | per source |
| `rl:{scope}:{key}` | token bucket | short |
| `run:{id}:events` | Redis Stream | 1 d |

Rules: never cache a failed validation, an errored fallback, or an INSUFFICIENT EVIDENCE
caused by a source outage. A cache hit sets `cache_hit: true` on the response and the trace.

## 5. Interfaces
Library-style inside the gateway: `ProfileRepository`, `IdeaRepository`,
`VerdictRepository`, `ApprovalRepository`, `Cache` (`get_verdict`, `put_verdict`,
`key_for(...)`). Migrations run as a k8s Job (`migrate`) before the gateway rolls out.

## 6. Kubernetes
StatefulSet `postgres` (image `pgvector/pgvector:pg16`, PVC 5 Gi, two databases `app` and
`kb`, created by an init SQL ConfigMap), StatefulSet or Deployment `redis:7-alpine`
(no persistence needed). Password in Secret `db-credentials`. Readiness: `pg_isready`,
`redis-cli ping`.

## 7. Failure modes
DB down → gateway `/ready` fails naming `postgres`; Redis down → cache misses, runs still
work slower, SSE falls back to polling.
