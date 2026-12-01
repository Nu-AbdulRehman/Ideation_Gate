# M3 Orchestrator — Design

Status: DRAFT v1 · Sources: D§3.1, D§3.2, D§4 M3, G§7 · Owner: **Member 2** (`MTH99910`)

## 1. Purpose
The supervisor. Runs the Validate and Discover workflows as explicit, testable state
machines; calls the other modules; enforces budgets, retries and timeouts; pauses for the
user (questions, approvals); re-runs only what changed; traces every decision.

## 2. State machines
**Validate** (D§3.2):
```
INTAKE ─► CLARIFY? ─► WAIT_ANSWER ─┐
   │                               ▼
   └──────────────────────────► EVIDENCE ─► (needs deep search & over budget?) ─► WAIT_APPROVAL
                                   │                                                   │ approve: SCOUT then back to EVIDENCE
                                   ▼                                                   │ decline: continue with what we have
                                SCORING (4 scorers parallel) ─► FEATURES ─► VERDICT ─► CHALLENGE ─► STABILITY ─► CARD ─► DONE
terminal: DONE | FAILED | STOPPED_BUDGET
```
- INTAKE: agent LLM extracts `{problem, customer, components[{name,size}], platform_deps}`.
- CLARIFY: deterministic rule. Ask only if a missing field feeds a gate or feature
  (customer → duplicate gate; components → feasibility gate). At most 2 questions (U5).
- EVIDENCE: M6 `/search` (k=30) with the idea and problem; compute n_sources, n_platforms.
  If below the evidence gate, estimate an on-demand scout (pages × cost) and ask M12
  `/budget-gate`; `needs_approval` → WAIT_APPROVAL (U4).
- SCORING: four M9 scorers via `asyncio.gather`, each with timeout and one retry.
- VERDICT: M11 `/verdict`. CHALLENGE: M8 `/skeptic` → M12 `/check` → M11 `/challenge-apply`.
- STABILITY: M11 sensitivity + what-would-make-GO (part of `/verdict` output).
- CARD: persist verdict + scores, publish `done`.

**Discover** (D§3.1):
```
REQUEST ─► NICHES (M7 /niches + M6) ─► loop round=1..3 { IDEATE ─► GAP_ANALYSE ─► SKEPTIC ─► CRITIC ─► PRUNE }
        ─► VALIDATE each survivor (child Validate runs, top N) ─► RANK ─► DONE
```
Stop the loop early when no idea was removed in a round. Max rounds from config (3).

**Challenge** run: one claim → skeptic → critic → `challenge-apply` → new verdict on same version.
**What-if** run: new `idea_version` = old + change → Validate from EVIDENCE with cached scorers.

## 3. Data and persistence
Own tables `runs`, `run_steps` (see M2). Run context (idea, profile snapshot, evidence ids,
scores, budget spent) as JSONB on `runs`. Each transition commits, so a pod restart
resumes from the last state.

## 4. Budgets (G§7)
`Budget{max_steps, max_tokens, max_pages, max_usd}` from `config/budgets.yaml`, per run kind.
`BudgetGuard.charge(kind, amount)` before every LLM call / fetch; breach → `STOPPED_BUDGET`
(or WAIT_APPROVAL for a deep search with the estimate). Groq cost counted from tokens × price
table in config; local models count tokens and latency, cost 0.

## 5. Events and traces
Every transition and call: `XADD run:{id}:events` (for the UI) and a TraceRecord to M13
(`kind=decision|llm_call|tool_call`, parent_step, tokens, cost, latency, retries, cache_hit).

## 6. Re-run only what changed
Scorer outputs cached by `score:{dimension}:{sha(idea_text+evidence_ids)}:{rubric}:{model}`.
What-if changes idea text → only scorers whose input hash changed are called. Evidence is
re-searched only if the problem/customer fields changed.

## 7. Internal API
| Method | Path | Purpose |
|---|---|---|
| POST | `/runs` | `{kind, user_id, idea_id?, version?, idea_text?, profile, niche?}` → `{run_id}` |
| GET | `/runs/{id}` | state + result |
| POST | `/runs/{id}/answer` | resume WAIT_ANSWER |
| POST | `/runs/{id}/approve` | resume WAIT_APPROVAL |
| POST | `/ideas/{id}/challenge` | start challenge run |
| POST | `/ideas/{id}/whatif` | start what-if run |

Runs execute as asyncio tasks in the pod (single replica is fine at this scale; state in
Postgres makes it restart-safe).

## 8. Timeouts and retries (config)
Scorer 30 s, agent LLM 60 s, M6 search 5 s, M11 2 s, scout 60 s; one retry with jittered
back-off; then fallback or a clean failure state.

## 9. Failure modes
| Failure | Behaviour |
|---|---|
| A scorer times out twice | that dimension abstains (score null, conf 0) → confidence drops → may become INSUFFICIENT EVIDENCE |
| Empty source / no evidence | evidence gate fails → INSUFFICIENT EVIDENCE with "what was missing" |
| Budget exceeded | STOPPED_BUDGET, event to UI with spend |
| Pod restart mid-run | resumes from persisted state |
