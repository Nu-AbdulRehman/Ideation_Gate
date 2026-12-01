# AI-usage log (D§6 item 4, G§11.2)

Every AI-assisted step is logged here as it happens. "What you changed" is mandatory even when the output was accepted as-is.

| Date | Tool | What you asked for | What you changed | Why |
|---|---|---|---|---|
| 2026-12-02 | Claude Code, task list in `caveman` format (chore/m14-foundation) | Strip Member 1's Day 0–1 work into ≤90-min tasks: write libs/contracts G§2 models (M2/M6/M13, G§2) · write libs/common app factory with health, ready, metrics (all, G§3) · write trace client (M13, G§7) · write HTTP client with one retry (all, CLAUDE.md §1.10) · write SQL migration runner (M2, D§4 M2) · write compose with pgvector and redis (M14, G§4.3) · write .env.example (M14, G§4.3) · write sources, models, budgets config (M5, G§5) · write pr-checks workflow (M14, G§8.1) · build M5 fetch, robots, rate limit, cache, sanitiser, /llm (M5, G§5) · build M4 scouts HN, GitHub, PH (M4, D§4 M4) · build M6i normalise, dedupe, chunk, embed, upsert (M6i, D§4 M6i) · build M6 hybrid search and evidence endpoints (M6, D§4 M6) · build M7 niches, trends, gaps, features (M7, D§4 M7) · build gateway auth, profile, runs, SSE, M2 repositories and cache (M1/M2, G§3) · build M13 trace store, registry, dashboard (M13, G§7) · write k8s base, overlays, NetworkPolicy (M14, G§9) | Accepted; items that need Member 2's modules (M3 run forwarding end to end, UI run screens, Jenkins) deferred | CLAUDE.md §6: `caveman` is mandatory at the start of a phase |
| 2026-12-02 | Claude Code, `ponytail` (chore/m14-foundation) | Decide how services share the G§2 contracts and how images get them | Record 0003: `libs/` package + repo-root build context. Rejected a package index (release step per schema change) and per-service copies (drift) | CLAUDE.md §3: contracts defined once; G§4.1 one image per module |
| 2026-12-02 | Claude Code, `ponytail` (chore/m14-foundation) | Decide the migration tool for `app` and `kb` | Record 0004: plain ordered SQL files + 25-line runner. Rejected Alembic (ORM tooling for raw SQL) and create-at-start (races, can't alter) | D§4 M2 asks for migrations, not a specific tool |
| 2026-12-02 | Claude Code, `ponytail` (chore/m14-foundation) | Record the ≥3 sources | Record 0005 ASSUMED: HN, GitHub, Product Hunt; Reddit fallback. Rejected the YC directory (no official API) | D§4 M4, G§5 |

## Task log

- 2026-12-02 · chore/m14-foundation · Shared foundation: `libs/contracts` (G§2 records + M5/M6 request models), `libs/common` (app factory with /health, /ready, /metrics; trace client; HTTP retry; SQL migration runner), compose with pgvector + Redis, `.env.example`, `config/{sources,models,budgets}.yaml`, decision records 0001, 0003–0005 (M14, M2, G§2–G§4).
