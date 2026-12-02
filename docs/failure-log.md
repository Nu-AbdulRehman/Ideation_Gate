# Failure log

Breakages, appended as they happen (CLAUDE.md §5). Feeds the report's "known limits".

| Date | What broke | Cause | Fix / status |
|---|---|---|---|
| 2026-12-02 | M6i gave most cards 8 near-identical chunks | A body shorter than one chunk was re-chunked from every offset until the 8-chunk cap | Fixed in 2da8e65: stop once the rest fits; regression test |
| 2026-12-02 | M6 keyword search returned nothing for natural-language questions | `websearch_to_tsquery` ANDs every word | Fixed in 02b3653: OR the words, rank by `ts_rank_cd`, at most 2 chunks per card |
| 2026-12-02 | M7 trend labels tracked our sampling, not the market | HN is sampled with a fixed number of pages per month, so raw counts are capped | Fixed in b5c82f5: slope on a niche's monthly share. Known limit: HN trends are relative, not absolute |
| 2026-12-02 | M7 found 1 gap on the real kb | Starting `gap_far_cosine: 0.6` sat below every complaint's nearest-product cosine (p5 0.666) | Fixed in 25fdafa: 0.70 from the measured distribution, 248 gaps |
| 2026-12-02 | UI CI and image scan failed | jsdom needs Node ≥ 22; fixable CRITICAL CVEs in the nginx Alpine base | Fixed in 581785b: Node 24, `apk upgrade` in the final stage |
| 2026-12-02 | kb OOM-killed at 768 Mi on its first real search in k3d | ONNX rerank with batch 64, full chunks and a thread per core grew to 1.67 GiB | Fixed in 1064402: batch 8, 600-char inputs, 2 threads, flat at ~650 MiB; resources re-measured (f3727a2) |
| 2026-12-02 | `seed_cluster.sh` hung piping the dump through `kubectl exec -i` from Git Bash | stdin streaming from Git Bash to `kubectl exec` stalls on a 40 MB stream | Fixed in 039bba5: `kubectl cp` the dump into the pod first |
| 2026-12-02 | C: drive full, Docker Desktop stopped responding | Image layers and build cache from repeated builds and k3d imports | Freed space by hand; restarted Docker. Known limit: the demo laptop needs ~25 GB free for a full rebuild |
| 2026-12-02 | Fresh k3d cluster: Traefik never installed, then the Ingress Middleware failed to apply | Docker Hub pulls returned `EOF` inside the node; the CRDs did not exist yet when `deploy.sh` ran | Pulled on the host and imported; `deploy.sh` now waits for the CRD (PR #27) |
| 2026-12-02 | `k3d image import` failed for all images in the default mode | Not diagnosed; `--mode direct` worked on the same images | README uses `--mode direct` (PR #27) |
| 2026-12-02 | `netpol_test.sh` showed an unlabelled pod reaching Ollama | kube-router adds a new pod to the policy a few seconds after it starts; the probe ran first | Test waits 15 s; the same pod is then refused (PR #27) |
