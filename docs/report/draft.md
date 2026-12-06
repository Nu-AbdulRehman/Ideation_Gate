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

- ~~Resources for M3, M8, M9, M10 and M12~~: done (`resources.md` measurements 4–6). Still open: the evaluation Job (#61), measured on its first run.
- ~~The retrieval baseline~~: done (#39, decision 0011: 20 queries, hybrid_rerank recall@10 0.499, MRR 0.859, nDCG 0.696).
- ~~The labelled verdict set~~: resolved in #72 (decision 0014). Next: the first evaluation run (#61) against it.
- The G§6.3 table (base vs fine-tuned vs hosted) and the G§10 before/after confusion matrices.
