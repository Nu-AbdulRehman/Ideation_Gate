# Module docs (M1 to M14)

Each module has a `DESIGN.md` (what and how it works: purpose, interfaces, data, algorithms,
failure modes, Kubernetes) and an `IMPLEMENTATION.md` (owner, files, tasks ≤ 90 min with
schedule slots, tests, done-when checklist, cut-if-late). They follow
`../01-SYSTEM-DESIGN.md`, `../03-SCHEDULE.md`, `../../CLAUDE.md` and `../../AGENTS.md`;
where they disagree, the PDFs win, then those files.

| Module | Folder | Owner |
|---|---|---|
| M1 Web UI and API Gateway | `M01-web-ui-gateway/` | Member 1 (gateway, UI shell) · Member 2 (run/verdict screens) |
| M2 Profile, Session and Cache | `M02-profile-session-cache/` | Member 1 |
| M3 Orchestrator | `M03-orchestrator/` | Member 2 |
| M4 Scout agents | `M04-scouts/` | Member 1 |
| M5 Tool Layer | `M05-tool-layer/` | Member 1 |
| M6 Knowledge Base (RAG) | `M06-knowledge-base/` | Member 1 |
| M6i Ingestion jobs | `M06i-ingestion/` | Member 1 |
| M7 Niche and Trend Analyst | `M07-niche-trend-analyst/` | Member 1 |
| M8 Idea Generator agents | `M08-idea-generator/` | Member 2 |
| M9 Validation agents | `M09-validation-agents/` | Member 2 |
| M10 Scoring Model | `M10-scoring-model/` | Member 2 |
| M10t Fine-tuning pipeline | `M10t-fine-tuning/` | Member 2 (hand-checking shared) |
| M11 Verdict Engine | `M11-verdict-engine/` | Member 2 |
| M12 Critic and Guardrails | `M12-critic-guardrails/` | Member 2 |
| M13 AgenticOps | `M13-agenticops/` | Member 1 (labelled set shared) |
| M14 Platform | `M14-platform/` | Member 1 (GitHub, Actions, k8s) · Member 2 (Jenkins) |

Member 1 = M. Abdul Rehman (24I-3001, `Nu-AbdulRehman`). Member 2 = M. Tahir Habib
(24I-3087, `MTH99910`).

## Assumed values to confirm (reversible, each needs a decision record)
- Effort hours per component size: S 8, M 20, L 45, XL 90, × 1.3 overhead (M9, M11 feasibility gate).
- Duplicate threshold cosine ≥ 0.88 with the same customer (M9, M11); competitor threshold 0.75.
- Discover validates the top 5 survivors (top 3 if late); max 6 ideas per round.
- Verdict labelled set: **32 ideas**, 8 per category (clear GO, clear NO-GO, borderline, thin evidence).
  The PDFs give no number for this set (G§10 only names the four categories), so 8 per category
  is our choice: enough to fill every cell of the 4×4 confusion matrix. Fixed PDF minimums, for
  contrast: ≥ 20 hand-written retrieval queries (D§4 M6) and ≥ 300 fine-tuning examples with
  ≥ 60 checked by hand (D§4 M10, G§6.1). Retrieval set: 20 queries (10 per member).
- Starting weights and thresholds exactly as D§5.3, changed only after G§10 tuning.
