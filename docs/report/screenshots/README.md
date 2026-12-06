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

Still to add:
- **Browser screenshots:** protected `main` with a PR's required checks, a merge-conflict PR (#46), a green and a failing GitHub Actions run, a green and a failing Jenkins run.
- **UI screens:** profile, Discover results, verdict card, Challenge, What-if, INSUFFICIENT EVIDENCE.
- **Traces:** a trace view, the dashboard, a drift report.
- **Fine-tuning:** the comparison table.
