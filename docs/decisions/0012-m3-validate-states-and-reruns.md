# 0012 — Validate states: challenge and stability are not Validate states, and a re-run scores again

| | |
|---|---|
| **Title** | Where M3's Validate machine stops, and what a re-run recomputes |
| **Status** | DECIDED (Member 2, 2026-12-06); Member 1 to confirm in the review of #45 |
| **Context** | `services/orchestrator/CLAUDE.md` lists challenge and stability among the Validate states and says a re-run re-runs only what changed. #45 reviewed this as missing. |
| **Options** | (1) Add CHALLENGE and STABILITY states to Validate, and cache per-dimension results so a re-run recomputes only the changed ones. (2) Keep Validate to INTAKE → VERDICT → CARD; challenge is its own run kind; stability stays inside M11. |
| **Decision** | (2). The user clicks a challenge after seeing a card, so it is a separate run (`kind=challenge`, state machine in `workflows.py`) with its own run id, steps and events. Stability (the sensitivity run) is computed by M11 inside the VERDICT step and comes back in the verdict (`stability`, `sensitivity`), so M3 has nothing to schedule for it. A re-run of an edited idea is a new version and is scored again from the start; a re-run of an unchanged version is answered by the gateway's verdict cache, whose key holds the idea version, profile version, rubric set, weights and engine versions (CLAUDE.md §1.11). |
| **Why** | A per-dimension partial re-run needs a second cache with its own invalidation rules, and a wrong hit there serves a stale score. The verdict cache already makes the repeat case free, and the new-version case is rare and takes seconds on the local scorer. |
| **Cost** | An edited idea pays for a full run. If measured run time makes that a problem, the partial re-run comes back as its own decision with a cache key that includes the evidence set. |
| **AI use** | Claude Code drafted this record from the review of #45. |
