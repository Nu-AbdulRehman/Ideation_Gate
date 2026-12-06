# Screenshots (D§6 item 3)

One line of caption per image. The cluster images are real terminal output, captured on Member 1's k3d cluster on 2026-12-06 and rendered to PNG (no edits to the text). The commands are in each image's first lines.

| File | Caption |
|---|---|
| `pods-2026-12-06.png` | All pods Running and Ready in `idea-validator`, dev overlay, every image tagged `2f1ceee`; gateway HPA at 3% of its 70% CPU target. |
| `netpol-2026-12-06.png` | NetworkPolicy test: every pod except `tools` (M5) is blocked from the internet, including critic, verdict and the four agent services. The `llm-client → ollama` line fails because nothing listens on the host's 11434 on this laptop (the Ollama host is Member 2's PC). |
| `smoke-2026-12-06.png` | Post-deploy smoke test: every Deployment rolled out, `/health` and `/ready` on every service, then register → login → profile through the Ingress. |
| `e2e-2026-12-06.png` | End-to-end check through the Ingress: Validate (verdict with evidence-cited scores and versions), its M13 trace, Challenge, What-if (none offered), Discover with gap evidence. |
| `rollout-2026-12-06.png` | Rolling update of every Deployment to `2f1ceee` with `scripts/deploy.sh` (`maxUnavailable: 0`). |
| `rollback-2026-12-06.png` | Rollback of the scorer to the previous image (`kubectl rollout undo`, `2f1ceee` → `9c770f6`), with the new pod Ready before the old one terminates, then rolled forward again with `deploy.sh`. |
| `retrieval-2026-12-06.png` | Retrieval quality on the live kb (13,146 cards after today's scheduled scouts) for the 20 hand-written queries. `hybrid_rerank` wins; nDCG@10 is 0.028 below the 2026-12-05 full-kb reference, which is the drift the nightly check flags (see `eval/results/retrieval-2026-12-06-livekb.json`). |
| `protected-main.png` | Branch ruleset on `main`: pull request required with 1 approval (stale approvals dismissed) and the six required status checks `lint`, `unit`, `ui`, `retrieval-gate`, `docker`, `manifests`. |
| `pr-required-checks.png` | PR #70 (Member 2's M3 fix) approved by the other member with a substantive review, merged into `dev` after all 6 required checks passed. |
| `merge-conflict.png` | PR #46: GitHub marked it conflicting with `dev`; the conflict was resolved by merging `dev` into the branch (`38997e6`), re-reviewed and merged with 6 checks green. |
| `actions-green.png` | A green `pr-checks` run (#74): lint, unit, ui, retrieval-gate, docker (build + Trivy scan of every image) and manifests. |
| `actions-failing.png` | A failing `pr-checks` run (#34): `lint` failed, so the PR could not merge until it was fixed. |
| `ui-profile.png` | U1: the saved student profile (skills, hours per week, weeks, team size, compute, goal, interests). |
| `ui-verdict-card.png` | U7: a NO-GO verdict card with score, confidence, STABLE, the four gates, and the six dimensions, each with its evidence sources or an abstention. |
| `ui-insufficient-evidence.png` | U10: INSUFFICIENT EVIDENCE: the card says confidence 30 % is below 50 % and names every dimension without an evidence-backed score, instead of guessing. |
| `challenge-verdict-points-ui.png` | U8: a Challenge on the Risk score: the skeptic objects, the critic checks it against evidence, M11 recomputes the card (run timeline SKEPTIC → CRITIC → CHALLENGE → CARD). |
| `run-trace.png` | M13 trace of a Challenge run: one tree per run id with agent, kind, model (`gemini-3.5-flash-lite`), provider, tokens, latency and the cited evidence ids. |
| `drift-latest-report.png` | M13 drift report after ingestion: freshness per source, niche coverage (20 niches, none under 10 cards) and the verdict distribution (PSI needs two full windows). |

| `discover-results-ui.png` | U3/U4: a Discover run streamed live (critic, prune, validate steps with cost) and its ranked result with the verdict chip and a link to the idea's card. |
| `devOps-dashboard.png` | M13 dashboard: cost per verdict, cache hit rate, scorer and agent fallback rates, blocked injections, latency per agent (p50/p95), approvals and runs by status. Taken before #82, so every run still shows as "running". |

| `whatif-v2.png` | U6 what-if: v1 of `idea_1fe8fac06461d772` was PIVOT 64 and offered "raise demand_pain 2 → 4 and differentiation 1 → 2 → stable GO 73". v2, re-run from v1, is GO 73, STABLE, confidence 0.88, every gate passing, with evidence-cited scores and engine m11@v1. |

Still to add:
- A green and a failing Jenkins run (Member 2).
- The fine-tuning comparison table (Member 2).
