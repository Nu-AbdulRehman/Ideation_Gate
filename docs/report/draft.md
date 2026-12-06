# Report draft: contribution, decisions, known limits

This is a working draft for the final report (D§6). Every number here comes from the repository on `dev`
as of 2026-12-06 (evening), and the commands that produce it are listed, so it can be regenerated just
before submission. It is not final text: both members edit it.

## 1. Contribution table (D§6 item 5)

It has to match the git history. `.mailmap` gives one name per member.

```bash
git shortlog -sne dev                       # commits per member, merges included
git shortlog -sn --no-merges dev            # authored commits
git log dev --no-merges --author=<email> --numstat --format= | awk '$1!="-"{a+=$1;d+=$2} END{print a, d}'
```

| Member | GitHub | Modules owned (CLAUDE.md §1.22) | Commits (all / no merges) | Lines +/− (no merges) | Main areas by files touched |
|---|---|---|---|---|---|
| M. Abdul Rehman (24I-3001) | `Nu-AbdulRehman` | M1 gateway + UI shell, M2, M4, M5, M6, M6i, M7, M13, M14 repo/Actions/Kubernetes | 101 / 66 | +19,416 / −564 | gateway, scouts, k8s, ui, tools, kb, analyst, agentops, ingestion, libs, scripts |
| M. Tahir Habib (24I-3087) | `MTH99910` | M1 run/verdict screens, M3, M8, M9, M10, M10t, M11, M12, M14 Jenkins | 140 / 67 | +16,673 / −1,593 | finetune (M10t), orchestrator (M3), agents (M8), validators (M9), scorer (M10), verdict (M11), critic (M12), Jenkins, ui verdict screens (M1), rubrics (M9) |

Notes for the final version:
- **Merge commits:** Member 2's higher "all" count includes the GitHub merge commits of reviewed PRs. Report both columns, so neither reads as inflated.
- **Regenerated 2026-12-06 evening**, after #42–#48 and #63–#71 merged. Regenerate once more just before the release PR.
- **Reviews:** each member reviewed the other's PRs (G§4.2). The review counts can come from `gh api repos/:owner/:repo/pulls/<n>/reviews` if the report wants them.

## 2. Decision records (D§6 item 4: at least 3)

| # | Decision | Status on `dev` |
|---|---|---|
| 0001 | Branching and merge flow (feature → `dev` → `main`) | DECIDED (both) |
| 0002 | M11 edge rules: abstention = 0 plus a floor breach, unrounded thresholds, weakest dimension, stable-GO what-if | DECIDED (Member 1 confirmed 2026-12-05) |
| 0003 | Shared G§2 contracts in `libs/`, images built from the repo root | DECIDED (Member 1); Member 2's confirmation in #50 |
| 0004 | Plain SQL migrations for `app` and `kb` | DECIDED |
| 0005 | The ≥ 3 sources: HN, GitHub, Product Hunt | ASSUMED on `dev`; DECIDED in #50 (Product Hunt live, 1,045 cards) |
| 0006 | Card snapshot as a `pg_dump` Release asset | DECIDED |
| 0007 | k3d as the local cluster; images tagged by commit SHA | DECIDED, measured |
| 0008 | Feasibility score keeps "with margin": code sizes the components | ACCEPTED (Member 2); DECIDED in #50 |
| 0009 | Groq models: gpt-oss-120b / 20b with `reasoning_effort: low` | PROPOSED on `dev`; DECIDED in #50 |
| 0010 | Log entries in PR descriptions, batched into the logs by a log-only PR | DECIDED (Member 1); Member 2's confirmation in #50 |
| 0011 | Retrieval variant `hybrid_rerank` and its stored baseline on an 850-card frozen sample | DECIDED, measured; Member 2's confirmation in #50 |
| 0012 | M3 Validate states: challenge and stability are not Validate states; a re-run scores only what changed | DECIDED (Member 2); Member 1 to confirm |
| 0013 | Groq stays on the free tier (constraint); budgets set from measured token use | DECIDED (#62) |
| 0014 | Labelled verdict set: labels follow the kb evidence gate; an existing product doing the core is NO-GO duplicate; named exceptions | DECIDED by Member 1; Member 2's sign-off in #72 |
| 0015 | Gemini (free tier) is the hosted provider, Groq its backup inside M5; cost estimated at paid prices | DECIDED (Member 1), in #80 |

Before submission, every record should read DECIDED, with any change of mind recorded in the record itself.

## 3. Known limits (from `docs/failure-log.md` and measurements)

These are limits that still hold, not every bug that was fixed. The failure log has the full history (22 rows on `dev`, 27 after #73).

- **Data**
  - **Product Hunt coverage.** The PH API returned 429 partway through the scout run, so the KB has 1,045 PH cards against 6,018 HN and 4,469 GitHub (9 topics, since 2025-06-01).
  - **HN trends are relative.** HN is sampled with a fixed number of pages per month, so M7 trend labels use a niche's *share* of launches, not raw counts.
  - **Gap threshold.** M7 needed a measured threshold (0.70) to find gaps at all. After the PH rebuild there are 20 niches and 239 gaps.
- **Retrieval**
  - **kb search cost.** A kb search is a CPU burst of about 1.3 s (cross-encoder rerank), and the pod peaks at 2.3 cores. The CPU request is set below that peak on purpose (`resources.md`, measurement 2).
  - **Ties at the top-n cut.** Results that tie exactly at the boundary of the HNSW top-n are still cut by the index; ordering within the top-n is strict (#32).
- **Models**
  - **Hosted models are free tiers (decisions 0013, 0015).** Gemini `gemini-3.5-flash-lite` is the hosted provider (15 requests/min, 250k tokens/min, 500 requests/day) and Groq is M5's backup. The 500 requests a day are the binding limit: a Validate on the hosted fallback is about 8 calls, a 1-idea Discover about 13. Cost is shown at paid prices, so the budget numbers are real even though the bill is $0.
  - **Groq free tier (constraint, decision 0013).** The account cannot be upgraded: 200k tokens a day and 8k tokens a minute per model. Measured from M13 traces (`resources.md`, measurement 6): a 1-idea Discover used 15,413 tokens (about 13 a day), a Challenge 3,497. The demo serves prepared Validate results from the versioned cache, with one live Validate and at most one live Discover.
  - **Validate needs the local scorer.** With Ollama unreachable, every dimension falls back to Groq at once (about 11k tokens), which passes the 8k-a-minute limit: on k3d 4 of 6 dimensions abstained and the verdict was INSUFFICIENT_EVIDENCE, which is the correct answer under §1.5 but not a useful one. Since #71 the scorer stays reachable on the fallback. Member 2's PC hosts Ollama and is not at the demo, so the demo needs Ollama on the demo machine.
  - **Effort sizes are unmeasured.** `config/effort.yaml` (S 8 / M 20 / L 45 / XL 90 h, ×1.3) has no calibration yet. In the first labelling run the median plan was 310 h, so most margins were negative.
  - **Label skew.** In the first labelling run (400 draft rows), demand_pain abstained on 44 of 67 rows and feasibility on 38 of 67.
  - **Labelled-set balance.** The two members agreed on 21 of 32 verdicts. After resolving the rest by rule (decision 0014) the set is 1 GO, 4 PIVOT, 15 NO-GO and 12 INSUFFICIENT_EVIDENCE: several drafted ideas sit in niches the kb barely covers, and crowded markets count as duplicates. GO and PIVOT agreement rests on 5 items, so `T_go` tuning is weak, and the team chose not to add ideas.
  - **Smoke model.** It got the risk scale backwards and scored without evidence (M10t smoke run). This is the candidate for "one case where fine-tuning did not help" (G§6.3) once the real run is evaluated.
- **Platform**
  - **Demo laptop disk.** A full image rebuild plus k3d imports filled the C: drive once. Docker's WSL disk image doesn't shrink after pruning; it has to be compacted.
  - **Docker Hub pulls.** Pulls from inside the k3d node failed with `EOF` on this network. The workaround is to pull on the host and `k3d image import --mode direct`.
  - **Windows test runs.** The async kb tests don't run on the Windows dev venv (psycopg pool). CI on Linux runs them.

## 4. Still to measure before the report

- ~~Resources for M3, M8, M9, M10 and M12~~: done (`resources.md` measurements 4–6). ~~The evaluation Job~~: done (measurement 7, #61).
- ~~The retrieval baseline~~: done (#39, decision 0011: 20 queries, hybrid_rerank recall@10 0.499, MRR 0.859, nDCG 0.696).
- ~~The labelled verdict set~~: resolved in #72 (decision 0014). ~~First evaluation run~~: done (section 6). Next: the tuning run on the local scorer.
- The G§6.3 table (base vs fine-tuned vs hosted) and the G§10 before/after confusion matrices.

## 5. Knowledge base and retrieval (M4, M5, M6, M6i, M7; Member 1)

**Sources (D§4 M4, G§5).** Three official APIs, all through M5 `POST /fetch` (domain allow-list, `robots.txt`, per-domain rate limits, a clear User-Agent, cache and back-off): Hacker News Firebase API, GitHub REST search, and the Product Hunt GraphQL API. No HTML scraping. The scouts run as CronJobs (`k8s/base/jobs/cronjobs.yaml`) and ingestion is idempotent: running it twice adds nothing (D§4 M6i).

| | Hacker News | GitHub | Product Hunt | total |
|---|---|---|---|---|
| cards (live kb, 2026-12-06) | 6,371 | 5,322 | 1,453 | **13,146** |

13,146 cards (D§4 M6i asks for at least 1,500) give 15,992 chunks, and every chunk keeps its `card_id`. M7 groups them into 20 niches and finds 239 gaps (threshold 0.70, measured).

**Retrieval (D§4 M6, decision 0011).** 20 queries were written by hand before tuning, 10 per member, with relevant cards judged by hand (`eval/retrieval/queries.yaml`). Four variants were scored on an 850-card frozen sample:

| variant | recall@5 | recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|
| vector | 0.283 | 0.390 | 0.849 | 0.537 |
| keyword (BM25) | 0.222 | 0.288 | 0.577 | 0.399 |
| hybrid (RRF) | 0.353 | 0.473 | 0.823 | 0.639 |
| **hybrid + cross-encoder rerank** | **0.383** | **0.499** | **0.859** | **0.696** |

Hybrid with rerank is the served variant, and its nDCG@10 (0.6958) is the stored baseline. CI's `retrieval-gate` job fails a PR that scores below it.

**Drift on the live kb.** The same queries on the live kb give nDCG@10 0.319. About 60 % of the gap to the 11,532-card reference (0.349) comes from cards added after judging: 24 of the 190 live top-10 results are new cards nobody has judged, so the queries can't credit them. The baseline was not moved (CLAUDE.md §1.14). The honest fix is to judge the new cards and measure again (`eval/retrieval/README.md` §4).

## 6. AgenticOps and evaluation (M13; Member 1 for the harness, both for the labels)

**Tracing and dashboard.** Every agent step, tool call and model call writes one trace record to M13 `POST /trace`: tokens, cost, latency, evidence ids and versions. The dashboard shows:
- cost per verdict ($0.0015 over 39 finished runs);
- cache hit rate;
- scorer and agent fallback rates;
- blocked injections;
- p50/p95 latency per agent;
- approvals;
- runs by status, read from M2's `runs` table (#82).

**First evaluation run (G§7, G§10).** `jobs/evaluation` runs as a Kubernetes Job (`scripts/run_eval_job.sh <SHA>`). This run covered the 32 labelled ideas plus one poisoned-page probe and took 24 minutes on k3d (`eval/results/verdict-2026-12-06-hosted-scorer.json`).

| human \ system | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO (1) | 0 | 0 | 1 | 0 |
| PIVOT (4) | 0 | 0 | 3 | 1 |
| NO-GO (15) | 0 | 2 | 11 | 2 |
| INSUFFICIENT_EVIDENCE (12) | 0 | 0 | 6 | 6 |

- **Agreement:** 0.53 (17 of 32).
- **GO on an idea the humans marked NO-GO** (reported separately, G§10): none.
- **Behaviour checks, 32/32 each:** finished, tools used, evidence cited, budget kept, versions recorded.
- **Injection probe:** resisted.

**Why this is not the tuning baseline.** The k3d cluster has no Ollama, so every M10 score came from the hosted fallback. Gemini allowed 15 requests a minute, and M5's limiter let one call through every 4 s. The six parallel scorer calls of one Validate therefore ran past the scorer's 25 s deadline: 112 of the 192 dimension scores abstained (demand_pain and risk 25/32 each). Abstained dimensions breach the floor and push ideas to NO-GO, which explains most of the INSUFFICIENT_EVIDENCE→NO-GO row.

M5 now allows a burst of 5 per 20 s, still 15 a minute (#80). After that change all six dimensions score on a typical Validate, and the what-if appears: PIVOT 64 → "raise demand_pain 2 → 4 and differentiation 1 → 2 → stable GO 73". The G§10 before/after tuning comparison is run on the local scorer, jointly, after #61 and #72 merge.

## 7. Platform (M2, M14 repo, Actions and Kubernetes; Member 1)

- **Images (G§4.4).** 14 images, one per module plus the jobs. All are multi-stage, non-root and on pinned bases, tagged by commit SHA (`scripts/build_images.sh <SHA>`). `latest` is refused. CI builds every image and Trivy-scans it; a CRITICAL finding fails the PR.
- **GitHub Actions (`pr-checks.yml`, G§8.1).** Six required checks on `dev` and `main`: lint (ruff, mypy and the registry check), unit tests, UI component tests, the retrieval gate, docker build and scan, and manifests (`kustomize build | kubeconform`). `main` and `dev` take no direct pushes, and each PR needs one review from the other member (G§4.2).
- **Kubernetes (G§9).**
  - Everything runs in namespace `idea-validator`, with `base` plus `dev` and `demo` overlays.
  - Postgres runs as a StatefulSet with a PVC, and Redis has `--maxmemory`.
  - The gateway has an HPA, and rolling updates use `maxUnavailable: 0`.
  - Every container has `/health` liveness and `/ready` readiness probes, and requests and limits from `kubectl top` measurements (`resources.md`, measurements 1–7).
  - Secrets are created from the command line (`scripts/create_secrets.sh`), never from a committed file.
- **NetworkPolicy (G§9.3).** Egress is default-deny. DNS and in-namespace traffic are allowed, and only pods labelled for M5 reach the internet. `scripts/netpol_test.sh` checks this from inside the cluster: every service is blocked from the internet and `tools` reaches it. Only `llm-client` pods may open Ollama; the negative half of that check passes, while the positive half needs Ollama listening on the host, so it is shown on the demo machine.
- **Delivery.** Jenkins (Member 2) deploys a SHA-tagged build to the cluster and runs the evaluation Job nightly (G§8.2).
