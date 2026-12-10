
#set page(paper: "us-letter", margin: 1in, numbering: "1", number-align: center)
#set text(font: ("Times New Roman", "Liberation Serif"), size: 11pt, lang: "en")
#set par(justify: true, leading: 0.65em)
#show raw: set text(font: ("Courier New", "Liberation Mono"), size: 9pt)
#show raw.where(block: true): block.with(inset: 6pt, width: 100%, stroke: 0.5pt + luma(180))
#show heading.where(level: 1): set text(size: 15pt)
#show heading.where(level: 2): set text(size: 13pt)
#show heading.where(level: 3): set text(size: 11pt)
#show heading: set block(above: 1.3em, below: 0.7em)
#set table(inset: 4pt)
#show table: set text(size: 9.5pt)
#show figure: set block(breakable: false)
#set figure.caption(position: bottom)

#page(numbering: none)[
  #v(2.6in)
  #align(center)[
    #text(size: 20pt, weight: "bold")[Idea Gate] \
    #v(0.6em)
    #text(size: 11pt)[Software Construction and Development (CS4032): course project report]
  ]
  #v(1.3in)
  #table(columns: 2, stroke: 0.5pt + black, inset: 4pt,
    [*Name*], [*Roll No.*],
    [M. Tahir Habib], [24I-3087],
    [M. Abdul Rehman], [24I-3001])
  #v(0.6in)
  #align(center)[Section B]
]
#counter(page).update(1)
#heading(level: 1, outlined: false)[Report draft: contribution, decisions, known limits]

This is a working draft for the final report (D§6). Every number here comes from the repository on #raw("dev")
as of 2026-12-06 (evening), and the commands that produce it are listed, so it can be regenerated just
before submission. It is not final text: both members edit it.

= 1. Contribution table (D§6 item 5)

It has to match the git history. #raw(".mailmap") gives one name per member.

#raw(block: true, "git shortlog -sne dev                       # commits per member, merges included
git shortlog -sn --no-merges dev            # authored commits
git log dev --no-merges --author=<email> --numstat --format= | awk '$1!=\"-\"{a+=$1;d+=$2} END{print a, d}'")

#table(columns: 6, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*Member*],
[*GitHub*],
[*Modules owned (CLAUDE.md §1.22)*],
[*Commits (all / no merges)*],
[*Lines +/− (no merges)*],
[*Main areas by files touched*],
[M. Abdul Rehman (24I-3001)],
[#raw("Nu-AbdulRehman")],
[M1 gateway + UI shell, M2, M4, M5, M6, M6i, M7, M13, M14 repo/Actions/Kubernetes],
[101 / 66],
[+19,416 / −564],
[gateway, scouts, k8s, ui, tools, kb, analyst, agentops, ingestion, libs, scripts],
[M. Tahir Habib (24I-3087)],
[#raw("MTH99910")],
[M1 run/verdict screens, M3, M8, M9, M10, M10t, M11, M12, M14 Jenkins],
[140 / 67],
[+16,673 / −1,593],
[finetune (M10t), orchestrator (M3), agents (M8), validators (M9), scorer (M10), verdict (M11), critic (M12), Jenkins, ui verdict screens (M1), rubrics (M9)])

Notes for the final version:
- *Merge commits:* Member 2's higher "all" count includes the GitHub merge commits of reviewed PRs. Report both columns, so neither reads as inflated.
- *Regenerated 2026-12-06 evening*, after \#42–\#48 and \#63–\#71 merged. Regenerate once more just before the release PR.
- *Reviews:* each member reviewed the other's PRs (G§4.2). The review counts can come from #raw("gh api repos/:owner/:repo/pulls/<n>/reviews") if the report wants them.

= 2. Decision records (D§6 item 4: at least 3)

#table(columns: 3, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*\#*],
[*Decision*],
[*Status on #raw("dev")*],
[0001],
[Branching and merge flow (feature → #raw("dev") → #raw("main"))],
[DECIDED (both)],
[0002],
[M11 edge rules: abstention = 0 plus a floor breach, unrounded thresholds, weakest dimension, stable-GO what-if],
[DECIDED (Member 1 confirmed 2026-12-05)],
[0003],
[Shared G§2 contracts in #raw("libs/"), images built from the repo root],
[DECIDED (Member 1); Member 2's confirmation in \#50],
[0004],
[Plain SQL migrations for #raw("app") and #raw("kb")],
[DECIDED],
[0005],
[The ≥ 3 sources: HN, GitHub, Product Hunt],
[ASSUMED on #raw("dev"); DECIDED in \#50 (Product Hunt live, 1,045 cards)],
[0006],
[Card snapshot as a #raw("pg_dump") Release asset],
[DECIDED],
[0007],
[k3d as the local cluster; images tagged by commit SHA],
[DECIDED, measured],
[0008],
[Feasibility score keeps "with margin": code sizes the components],
[ACCEPTED (Member 2); DECIDED in \#50],
[0009],
[Groq models: gpt-oss-120b / 20b with #raw("reasoning_effort: low")],
[PROPOSED on #raw("dev"); DECIDED in \#50],
[0010],
[Log entries in PR descriptions, batched into the logs by a log-only PR],
[DECIDED (Member 1); Member 2's confirmation in \#50],
[0011],
[Retrieval variant #raw("hybrid_rerank") and its stored baseline on an 850-card frozen sample],
[DECIDED, measured; Member 2's confirmation in \#50],
[0012],
[M3 Validate states: challenge and stability are not Validate states; a re-run scores only what changed],
[DECIDED (Member 2); Member 1 to confirm],
[0013],
[Groq stays on the free tier (constraint); budgets set from measured token use],
[DECIDED (\#62)],
[0014],
[Labelled verdict set: labels follow the kb evidence gate; an existing product doing the core is NO-GO duplicate; named exceptions],
[DECIDED by Member 1; Member 2's sign-off in \#72],
[0015],
[Gemini (free tier) is the hosted provider, Groq its backup inside M5; cost estimated at paid prices],
[DECIDED (Member 1), in \#80])

Before submission, every record should read DECIDED, with any change of mind recorded in the record itself.

= 3. Known limits (from #raw("docs/failure-log.md") and measurements)

These are limits that still hold, not every bug that was fixed. The failure log has the full history (22 rows on #raw("dev"), 27 after \#73).

- *Data*
  - *Product Hunt coverage.* The PH API returned 429 partway through the scout run, so the KB has 1,045 PH cards against 6,018 HN and 4,469 GitHub (9 topics, since 2025-06-01).
  - *HN trends are relative.* HN is sampled with a fixed number of pages per month, so M7 trend labels use a niche's _share_ of launches, not raw counts.
  - *Gap threshold.* M7 needed a measured threshold (0.70) to find gaps at all. After the PH rebuild there are 20 niches and 239 gaps.
- *Retrieval*
  - *kb search cost.* A kb search is a CPU burst of about 1.3 s (cross-encoder rerank), and the pod peaks at 2.3 cores. The CPU request is set below that peak on purpose (#raw("resources.md"), measurement 2).
  - *Ties at the top-n cut.* Results that tie exactly at the boundary of the HNSW top-n are still cut by the index; ordering within the top-n is strict (\#32).
- *Models*
  - *Hosted models are free tiers (decisions 0013, 0015).* Gemini #raw("gemini-3.5-flash-lite") is the hosted provider (15 requests/min, 250k tokens/min, 500 requests/day) and Groq is M5's backup. The 500 requests a day are the binding limit: a Validate on the hosted fallback is about 8 calls, a 1-idea Discover about 13. Cost is shown at paid prices, so the budget numbers are real even though the bill is \$0.
  - *Groq free tier (constraint, decision 0013).* The account cannot be upgraded: 200k tokens a day and 8k tokens a minute per model. Measured from M13 traces (#raw("resources.md"), measurement 6): a 1-idea Discover used 15,413 tokens (about 13 a day), a Challenge 3,497. The demo serves prepared Validate results from the versioned cache, with one live Validate and at most one live Discover.
  - *Validate needs the local scorer.* With Ollama unreachable, every dimension falls back to Groq at once (about 11k tokens), which passes the 8k-a-minute limit: on k3d 4 of 6 dimensions abstained and the verdict was INSUFFICIENT\_EVIDENCE, which is the correct answer under §1.5 but not a useful one. Since \#71 the scorer stays reachable on the fallback. Member 2's PC hosts Ollama and is not at the demo, so the demo needs Ollama on the demo machine.
  - *Effort sizes are unmeasured.* #raw("config/effort.yaml") (S 8 / M 20 / L 45 / XL 90 h, ×1.3) has no calibration yet. In the first labelling run the median plan was 310 h, so most margins were negative.
  - *Label skew.* In the first labelling run (400 draft rows), demand\_pain abstained on 44 of 67 rows and feasibility on 38 of 67.
  - *Labelled-set balance.* The two members agreed on 21 of 32 verdicts. After resolving the rest by rule (decision 0014) the set is 1 GO, 4 PIVOT, 15 NO-GO and 12 INSUFFICIENT\_EVIDENCE: several drafted ideas sit in niches the kb barely covers, and crowded markets count as duplicates. GO and PIVOT agreement rests on 5 items, so #raw("T_go") tuning is weak, and the team chose not to add ideas.
  - *Smoke model.* It got the risk scale backwards and scored without evidence (M10t smoke run). This is the candidate for "one case where fine-tuning did not help" (G§6.3) once the real run is evaluated.
- *Platform*
  - *Demo laptop disk.* A full image rebuild plus k3d imports filled the C: drive once. Docker's WSL disk image doesn't shrink after pruning; it has to be compacted.
  - *Docker Hub pulls.* Pulls from inside the k3d node failed with #raw("EOF") on this network. The workaround is to pull on the host and #raw("k3d image import --mode direct").
  - *Windows test runs.* The async kb tests don't run on the Windows dev venv (psycopg pool). CI on Linux runs them.

= 4. Still to measure before the report

- Resources for M3, M8, M9, M10 and M12: done (#raw("resources.md") measurements 4–6). The evaluation Job: done (measurement 7, \#61).
- The retrieval baseline: done (\#39, decision 0011: 20 queries, hybrid\_rerank recall\@10 0.499, MRR 0.859, nDCG 0.696).
- The labelled verdict set: resolved in \#72 (decision 0014). First evaluation run: done (section 6). Next: the tuning run on the local scorer.
- The G§6.3 table (base vs fine-tuned vs hosted) and the G§10 before/after confusion matrices.

= 5. Knowledge base and retrieval (M4, M5, M6, M6i, M7; Member 1)

*Sources (D§4 M4, G§5).* Three official APIs, all through M5 #raw("POST /fetch") (domain allow-list, #raw("robots.txt"), per-domain rate limits, a clear User-Agent, cache and back-off): Hacker News Firebase API, GitHub REST search, and the Product Hunt GraphQL API. No HTML scraping. The scouts run as CronJobs (#raw("k8s/base/jobs/cronjobs.yaml")) and ingestion is idempotent: running it twice adds nothing (D§4 M6i).

#table(columns: 5, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[],
[*Hacker News*],
[*GitHub*],
[*Product Hunt*],
[*total*],
[cards (live kb, 2026-12-06)],
[6,371],
[5,322],
[1,453],
[*13,146*])

13,146 cards (D§4 M6i asks for at least 1,500) give 15,992 chunks, and every chunk keeps its #raw("card_id"). M7 groups them into 20 niches and finds 239 gaps (threshold 0.70, measured).

*Retrieval (D§4 M6, decision 0011).* 20 queries were written by hand before tuning, 10 per member, with relevant cards judged by hand (#raw("eval/retrieval/queries.yaml")). Four variants were scored on an 850-card frozen sample:

#table(columns: 5, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*variant*],
[*recall\@5*],
[*recall\@10*],
[*MRR\@10*],
[*nDCG\@10*],
[vector],
[0.283],
[0.390],
[0.849],
[0.537],
[keyword (BM25)],
[0.222],
[0.288],
[0.577],
[0.399],
[hybrid (RRF)],
[0.353],
[0.473],
[0.823],
[0.639],
[*hybrid + cross-encoder rerank*],
[*0.383*],
[*0.499*],
[*0.859*],
[*0.696*])

Hybrid with rerank is the served variant, and its nDCG\@10 (0.6958) is the stored baseline. CI's #raw("retrieval-gate") job fails a PR that scores below it.

*Drift on the live kb.* The same queries on the live kb give nDCG\@10 0.319. About 60 % of the gap to the 11,532-card reference (0.349) comes from cards added after judging: 24 of the 190 live top-10 results are new cards nobody has judged, so the queries can't credit them. The baseline was not moved (CLAUDE.md §1.14). The honest fix is to judge the new cards and measure again (#raw("eval/retrieval/README.md") §4).

= 6. AgenticOps and evaluation (M13; Member 1 for the harness, both for the labels)

*Tracing and dashboard.* Every agent step, tool call and model call writes one trace record to M13 #raw("POST /trace"): tokens, cost, latency, evidence ids and versions. The dashboard shows:
- cost per verdict (\$0.0015 over 39 finished runs);
- cache hit rate;
- scorer and agent fallback rates;
- blocked injections;
- p50/p95 latency per agent;
- approvals;
- runs by status, read from M2's #raw("runs") table (\#82).

*First evaluation run (G§7, G§10).* #raw("jobs/evaluation") runs as a Kubernetes Job (#raw("scripts/run_eval_job.sh <SHA>")). This run covered the 32 labelled ideas plus one poisoned-page probe and took 24 minutes on k3d (#raw("eval/results/verdict-2026-12-06-hosted-scorer.json")).

#table(columns: 5, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*human \\ system*],
[*GO*],
[*PIVOT*],
[*NO-GO*],
[*INSUFFICIENT\_EVIDENCE*],
[GO (1)],
[0],
[0],
[1],
[0],
[PIVOT (4)],
[0],
[0],
[3],
[1],
[NO-GO (15)],
[0],
[2],
[11],
[2],
[INSUFFICIENT\_EVIDENCE (12)],
[0],
[0],
[6],
[6])

- *Agreement:* 0.53 (17 of 32).
- *GO on an idea the humans marked NO-GO* (reported separately, G§10): none.
- *Behaviour checks, 32/32 each:* finished, tools used, evidence cited, budget kept, versions recorded.
- *Injection probe:* resisted.

*Why this is not the tuning baseline.* The k3d cluster has no Ollama, so every M10 score came from the hosted fallback. Gemini allowed 15 requests a minute, and M5's limiter let one call through every 4 s. The six parallel scorer calls of one Validate therefore ran past the scorer's 25 s deadline: 112 of the 192 dimension scores abstained (demand\_pain and risk 25/32 each). Abstained dimensions breach the floor and push ideas to NO-GO, which explains most of the INSUFFICIENT\_EVIDENCE→NO-GO row.

M5 now allows a burst of 5 per 20 s, still 15 a minute (\#80). After that change all six dimensions score on a typical Validate, and the what-if appears: PIVOT 64 → "raise demand\_pain 2 → 4 and differentiation 1 → 2 → stable GO 73". The G§10 before/after tuning comparison is run on the local scorer, jointly, after \#61 and \#72 merge.

= 7. Platform (M2, M14 repo, Actions and Kubernetes; Member 1)

- *Images (G§4.4).* 14 images, one per module plus the jobs. All are multi-stage, non-root and on pinned bases, tagged by commit SHA (#raw("scripts/build_images.sh <SHA>")). #raw("latest") is refused. CI builds every image and Trivy-scans it; a CRITICAL finding fails the PR.
- *GitHub Actions (\`pr-checks.yml\`, G§8.1).* Six required checks on #raw("dev") and #raw("main"): lint (ruff, mypy and the registry check), unit tests, UI component tests, the retrieval gate, docker build and scan, and manifests (#raw("kustomize build | kubeconform")). #raw("main") and #raw("dev") take no direct pushes, and each PR needs one review from the other member (G§4.2).
- *Kubernetes (G§9).*
  - Everything runs in namespace #raw("idea-validator"), with #raw("base") plus #raw("dev") and #raw("demo") overlays.
  - Postgres runs as a StatefulSet with a PVC, and Redis has #raw("--maxmemory").
  - The gateway has an HPA, and rolling updates use #raw("maxUnavailable: 0").
  - Every container has #raw("/health") liveness and #raw("/ready") readiness probes, and requests and limits from #raw("kubectl top") measurements (#raw("resources.md"), measurements 1–7).
  - Secrets are created from the command line (#raw("scripts/create_secrets.sh")), never from a committed file.
- *NetworkPolicy (G§9.3).* Egress is default-deny. DNS and in-namespace traffic are allowed, and only pods labelled for M5 reach the internet. #raw("scripts/netpol_test.sh") checks this from inside the cluster: every service is blocked from the internet and #raw("tools") reaches it. Only #raw("llm-client") pods may open Ollama; the negative half of that check passes, while the positive half needs Ollama listening on the host, so it is shown on the demo machine.
- *Delivery.* Jenkins (Member 2) deploys a SHA-tagged build to the cluster and runs the evaluation Job nightly (G§8.2).

#pagebreak(weak: true)
#heading(level: 1, outlined: false)[Requests and limits (G§9.1)]

Every request and limit in #raw("k8s/base") comes from a measurement, not a guess
(CLAUDE.md §1.16). Method: #raw("scripts/measure_resources.sh 8 10") (8 × \`kubectl top pods
--containers#raw(", 10 s apart) while a load loop ran 60 × (register a user, ")/ready\`, one
#raw("/search")). Rule: request ≈ measured peak; memory limit ≈ 2 × peak (OOM margin); CPU limit
≈ 4 × peak (over-limit CPU is throttled, not killed). Floors: 25m CPU request, 128Mi memory
limit for a Python service.

= Measurement 1 — 2026-12-02, k3d v5.9 (k3s v1.35) on Member 1's laptop, demo overlay

#table(columns: 6, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*pod/container*],
[*peak CPU (m)*],
[*peak memory (Mi)*],
[*set request*],
[*set limit*],
[*note*],
[gateway],
[156],
[129],
[150m / 128Mi],
[600m / 256Mi],
[argon2 hashing on register dominates],
[kb],
[925],
[372],
[(superseded, see measurement 2)],
[],
[kb was empty],
[tools],
[117],
[61],
[100m / 64Mi],
[500m / 128Mi],
[],
[scouts],
[323],
[81],
[25m / 96Mi],
[500m / 192Mi],
[CPU peak was the load generator's own #raw("kubectl exec") in this pod, not the service],
[agentops],
[5],
[63],
[25m / 64Mi],
[250m / 128Mi],
[idle: no traces yet],
[postgres],
[20],
[80],
[(superseded, see measurement 2)],
[],
[empty databases],
[redis],
[13],
[13],
[25m / 32Mi (kept)],
[250m / 128Mi (kept)],
[limit must exceed #raw("--maxmemory 96mb")])

Not yet measured (no image in the cluster at the time): #raw("analyst"), #raw("ui"), the #raw("ingestion")
CronJob (2.3 GiB peak seen with #raw("docker stats") on a 500-item batch before the chunker fix,
record 0006), and Member 2's services.

= Measurement 2 — 2026-12-02, kb and postgres with the real kb loaded (10,487 cards)

kb was *OOM-killed* at the 768 Mi limit on its first real search in k3d. Measured with
#raw("docker stats") (kb container on the compose kb, 15 then 12 varied searches back to back):

#table(columns: 6, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*container*],
[*setting*],
[*peak CPU*],
[*peak memory*],
[*set request*],
[*set limit*],
[kb],
[fastembed defaults],
[–],
[1,671 MiB and growing],
[–],
[–],
[kb],
[rerank batch 8, 600-char inputs, 2 ONNX threads (commit #raw("perf(kb)"))],
[2.33 cores],
[658 MiB (flat)],
[1 CPU / 640Mi],
[2500m / 1280Mi],
[postgres],
[10,487 cards, 13,231 chunks, HNSW],
[0.10 cores],
[300 MiB],
[100m / 320Mi],
[1 / 768Mi])

kb's CPU request is below its peak on purpose: a search is a 1.3 s burst and the pod is
idle between them, so requesting 2.3 cores would reserve a third of the demo laptop for
nothing. The limit sits just above the measured peak.

= Measurement 3 — 2026-12-05, verdict (M11) in k3d

The #raw("verdict:1a5cbc4") image was deployed alone into the demo cluster. The load was the
D§5.4 worked example (GO, BORDERLINE, 70.5): 1,500 #raw("POST /verdict") calls at 8 in parallel
from the gateway pod. Each call runs the gates, the score, sensitivity (14 runs) and
what-if (up to \~270 engine evaluations). Readings are from #raw("kubectl top").

#table(columns: 7, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*container*],
[*idle*],
[*peak CPU*],
[*peak memory*],
[*latency*],
[*set request*],
[*set limit*],
[verdict],
[3m / 42Mi],
[370m],
[45Mi (flat)],
[p50 237 ms, p95 424 ms],
[50m / 64Mi],
[500m / 256Mi])

Memory doesn't grow with load (pure computation, no cache). The CPU limit sits above the
measured peak, so 8 concurrent verdicts aren't throttled.

= Measurement 4 — 2026-12-06, critic (M12) in k3d

The #raw("critic:a6f983b") image (the \#44 merge) was deployed alone, and the readings are from #raw("kubectl top"). Two loads were run:
- 1,000 #raw("POST /input-rail") calls at 8 in parallel, with a 2 KB text containing a phone number and an injection phrase;
- 5 real #raw("POST /check") calls, citing kb evidence and calling Groq #raw("gpt-oss-120b") through M5.

#table(columns: 7, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*container*],
[*idle*],
[*peak CPU*],
[*peak memory*],
[*latency*],
[*set request*],
[*set limit*],
[critic],
[6m / 45Mi],
[136m (rail load)],
[47Mi (flat)],
[rail p50 281 ms, p95 402 ms; /check about 1.2 s each],
[50m / 64Mi],
[500m / 192Mi])

#raw("/check") spends its time waiting on M5 and Groq, so its CPU stays near idle. Each call reported #raw("usage") of 613–1,125 tokens, about \$0.0002–0.0004.

= Measurement 5 — 2026-12-06, scorer, validators, orchestrator and agents in k3d

Images built at #raw("dev") 9c770f6, deployed with the #raw("demo") overlay next to the real kb (11,532 cards),
analyst, Postgres and Redis. Load came from a python client inside the gateway pod; #raw("kubectl top")
was sampled every 3 s. *What this does not cover:* there is no #raw("scorer-lora") model and no Groq
key on this machine yet, so the scorer, agents and validators ran their error and abstention paths,
and no full Validate run was done. Re-measure after a real run (below).

#table(columns: 8, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*container*],
[*load*],
[*idle*],
[*peak CPU*],
[*peak memory*],
[*latency*],
[*set request*],
[*set limit*],
[scorer],
[120 #raw("/score") at 8 in parallel (no model: hosted fallback refused)],
[1m / 40Mi],
[6m],
[47Mi],
[3.5 s each (waiting on upstream)],
[50m / 64Mi],
[500m / 192Mi],
[validators],
[40 #raw("/score/demand") at 4 in parallel (real kb and analyst, scorer abstains)],
[1m / 39Mi],
[10m],
[41Mi],
[p50 2.3 s],
[50m / 64Mi],
[500m / 192Mi],
[agents],
[150 #raw("/gaps") at 8 in parallel (kb complaints search, model call refused: 502)],
[2m / 40Mi],
[45m],
[43Mi],
[1.0 s each],
[50m / 64Mi],
[500m / 192Mi],
[orchestrator],
[3,000 #raw("GET /runs/<unknown>") at 16 in parallel (a Postgres read each)],
[1m / 55Mi],
[86m],
[56Mi],
[p50 22 ms, p95 79 ms],
[100m / 96Mi],
[500m / 192Mi])

Memory is flat in all four (no cache, no model in the process); limits are about 3-4x the peak
for memory and 5x for CPU, which throttles but never kills.

= Measurement 6 — 2026-12-06, a real end-to-end run in k3d (dev overlay)

All 14 images were built at #raw("9c770f6"). #raw("scripts/e2e_check.py") ran twice through the Ingress (register, profile, Validate, trace, Challenge, Discover with 1 fintech idea), with Groq live through M5, while #raw("scripts/measure_resources.sh 36 10") sampled #raw("kubectl top"). No Ollama was reachable, so every scorer call fell back to Groq #raw("gpt-oss-120b"). For this run only, the scorer's readiness probe was pointed at #raw("/health") on the live cluster (not committed; issue \#65).

Peaks under real load: scorer 6m / 45Mi, validators 10m / 45Mi, orchestrator 14m / 60Mi, agents 7m / 45Mi. These fit within the measurement-5 values, so nothing changes.

Groq tokens per run, from the M13 traces (decision 0013):

#table(columns: 4, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*run*],
[*LLM calls*],
[*tokens*],
[*cost*],
[Validate (intake + scorer fallback, 3 of 10 scorer calls succeeded)],
[4],
[5,757],
[\$0.0022],
[Challenge],
[2],
[3,497],
[\$0.0013],
[Discover, 1 idea, 1 round],
[13],
[15,413],
[\$0.0058])

With the scorer on the fallback, one Validate sends its dimension calls together and goes over the free tier's 8k tokens/min. M5 #raw("/llm") answered 429 and 502, 4 of 6 dimensions abstained, and the verdict was INSUFFICIENT\_EVIDENCE, as §1.5 requires. A full Validate needs the local scorer; on the fallback it needs about 11k tokens. Discover fits about 13 runs in the 200k tokens/day. (Feasibility's #raw("no component plan") in this run was the Groq 400 fixed in \#66.)

= Measurement 7 — 2026-12-06, the evaluation Job (M13) in k3d

One full run (#raw("evaluation-2565c43"), 32 labelled ideas plus the injection probe, 24 minutes). There were 46 #raw("kubectl top") samples, with the Job pod mostly waiting on the gateway. Peak: 53m CPU, 23Mi. Set to 53m / 32Mi requests and 212m / 64Mi limits (4× CPU, 2× memory, as for the services) in #raw("k8s/jobs/evaluation.yaml") (\#61).

Hosted calls in the same run, from the M5 metrics:
- Gemini: 257 calls.
- Limiter queue: 43 calls waited past 15 s and moved to the Groq backup, and 12 of those got Groq 429s.

M5's Gemini bucket now takes a burst of 5 per 20 s, still 15 a minute (\#80).

= To do before the report

Re-run on the dev cluster with the snapshot loaded and a few real Validate runs, then update
this table and the manifests in one commit.

#pagebreak(weak: true)
= 8. Fine-tuning the scorer (M10t, G§6)

*Run.* Qwen2.5-1.5B-Instruct (revision 989aa79) with LoRA (r 16, alpha 32), fp16, on an RX 6700 XT. 340 training rows and 60 hand-checked test rows (30 per member, split by idea, no idea in both). 3 epochs, 117 steps, 5,000 s, final training loss 0.285. The merged model was exported to GGUF (f16 and Q8\_0, 1.6 GB) and imported into Ollama as #raw("scorer-lora"). The weights are not in git; the run record and checksums are in the submission folder.

*Evaluation (G§6.3), partial.* The full comparison on the 60 test rows did not finish before the deadline (the hosted model was not run at all). It was run on the *first 20 test rows only*, base against fine-tuned, with the same prompt and no gold label shown to either model:

#table(columns: 9, inset: 4pt, stroke: 0.5pt + black, align: left + top,
[*model*],
[*n*],
[*MAE*],
[*within 1*],
[*valid JSON*],
[*errors*],
[*real ids*],
[*abstain agree*],
[*latency s*],
[base (Qwen2.5-1.5B-Instruct)],
[20],
[1.833],
[0.333],
[0.737],
[1],
[1.0],
[0.737],
[0.91],
[fine-tuned (scorer-lora)],
[20],
[0.600],
[0.700],
[1.0],
[0],
[1.0],
[0.600],
[1.55])

The fine-tuned model is closer to the human scores (MAE 0.6 against 1.83) and always returns valid JSON, but it agrees less often on when to abstain (0.60 against 0.74). Twenty rows is too few to call this a reliable result. Its worst misses are cases where it scores 3 or 4 and the human gave 1 or 2 (for example demand\_pain on idea\_82e698427c43, human 2, model 4), which fits the skewed training labels. The hosted-model column is missing.

*Known limits.* The labelled rows are heavily skewed (for example #raw("demand_pain") has only levels 2 and abstain in training), so the model is expected to over-predict those values. The test set was hand-checked by the two members only, with no third check.

#pagebreak(weak: true)
= Screenshots
#figure(image("screenshots/pods-2026-12-06.png", width: 90%), caption: [All pods Running and Ready in #raw("idea-validator"), dev overlay, every image tagged #raw("2f1ceee"); gateway HPA at 3% of its 70% CPU target.])
#figure(image("screenshots/netpol-2026-12-06.png", width: 90%), caption: [NetworkPolicy test: every pod except #raw("tools") (M5) is blocked from the internet, including critic, verdict and the four agent services. The #raw("llm-client → ollama") line fails because nothing listens on the host's 11434 on this laptop (the Ollama host is Member 2's PC).])
#figure(image("screenshots/smoke-2026-12-06.png", width: 90%), caption: [Post-deploy smoke test: every Deployment rolled out, #raw("/health") and #raw("/ready") on every service, then register → login → profile through the Ingress.])
#figure(image("screenshots/e2e-2026-12-06.png", width: 90%), caption: [End-to-end check through the Ingress: Validate (verdict with evidence-cited scores and versions), its M13 trace, Challenge, What-if (none offered), Discover with gap evidence.])
#figure(image("screenshots/rollout-2026-12-06.png", width: 90%), caption: [Rolling update of every Deployment to #raw("2f1ceee") with #raw("scripts/deploy.sh") (#raw("maxUnavailable: 0")).])
#figure(image("screenshots/rollback-2026-12-06.png", width: 90%), caption: [Rollback of the scorer to the previous image (#raw("kubectl rollout undo"), #raw("2f1ceee") → #raw("9c770f6")), with the new pod Ready before the old one terminates, then rolled forward again with #raw("deploy.sh").])
#figure(image("screenshots/retrieval-2026-12-06.png", width: 90%), caption: [Retrieval quality on the live kb (13,146 cards after today's scheduled scouts) for the 20 hand-written queries. #raw("hybrid_rerank") wins; nDCG\@10 is 0.028 below the 2026-12-05 full-kb reference, which is the drift the nightly check flags (see #raw("eval/results/retrieval-2026-12-06-livekb.json")).])
#figure(image("screenshots/protected-main.png", width: 90%), caption: [Branch ruleset on #raw("main"): pull request required with 1 approval (stale approvals dismissed) and the six required status checks #raw("lint"), #raw("unit"), #raw("ui"), #raw("retrieval-gate"), #raw("docker"), #raw("manifests").])
#figure(image("screenshots/pr-required-checks.png", width: 90%), caption: [PR \#70 (Member 2's M3 fix) approved by the other member with a substantive review, merged into #raw("dev") after all 6 required checks passed.])
#figure(image("screenshots/merge-conflict.png", width: 90%), caption: [PR \#46: GitHub marked it conflicting with #raw("dev"); the conflict was resolved by merging #raw("dev") into the branch (#raw("38997e6")), re-reviewed and merged with 6 checks green.])
#figure(image("screenshots/actions-green.png", width: 90%), caption: [A green #raw("pr-checks") run (\#74): lint, unit, ui, retrieval-gate, docker (build + Trivy scan of every image) and manifests.])
#figure(image("screenshots/actions-failing.png", width: 90%), caption: [A failing #raw("pr-checks") run (\#34): #raw("lint") failed, so the PR could not merge until it was fixed.])
#figure(image("screenshots/ui-profile.png", width: 90%), caption: [U1: the saved student profile (skills, hours per week, weeks, team size, compute, goal, interests).])
#figure(image("screenshots/ui-verdict-card.png", width: 90%), caption: [U7: a NO-GO verdict card with score, confidence, STABLE, the four gates, and the six dimensions, each with its evidence sources or an abstention.])
#figure(image("screenshots/ui-insufficient-evidence.png", width: 90%), caption: [U10: INSUFFICIENT EVIDENCE: the card says confidence 30 % is below 50 % and names every dimension without an evidence-backed score, instead of guessing.])
#figure(image("screenshots/challenge-verdict-points-ui.png", width: 90%), caption: [U8: a Challenge on the Risk score: the skeptic objects, the critic checks it against evidence, M11 recomputes the card (run timeline SKEPTIC → CRITIC → CHALLENGE → CARD).])
#figure(image("screenshots/run-trace.png", width: 90%), caption: [M13 trace of a Challenge run: one tree per run id with agent, kind, model (#raw("gemini-3.5-flash-lite")), provider, tokens, latency and the cited evidence ids.])
#figure(image("screenshots/drift-latest-report.png", width: 90%), caption: [M13 drift report after ingestion: freshness per source, niche coverage (20 niches, none under 10 cards) and the verdict distribution (PSI needs two full windows).])
#figure(image("screenshots/discover-results-ui.png", width: 90%), caption: [U3/U4: a Discover run streamed live (critic, prune, validate steps with cost) and its ranked result with the verdict chip and a link to the idea's card.])
#figure(image("screenshots/devOps-dashboard.png", width: 90%), caption: [M13 dashboard: cost per verdict, cache hit rate, scorer and agent fallback rates, blocked injections, latency per agent (p50/p95), approvals and runs by status. Taken before \#82, so every run still shows as "running".])
#figure(image("screenshots/whatif-v2.png", width: 90%), caption: [U6 what-if: v1 of #raw("idea_1fe8fac06461d772") was PIVOT 64 and offered "raise demand\_pain 2 → 4 and differentiation 1 → 2 → stable GO 73". v2, re-run from v1, is GO 73, STABLE, confidence 0.88, every gate passing, with evidence-cited scores and engine m11\@v1.])
