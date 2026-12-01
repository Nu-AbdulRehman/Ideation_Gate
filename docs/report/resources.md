# Requests and limits (G§9.1)

Every request and limit in `k8s/base` comes from a measurement, not a guess
(CLAUDE.md §1.16). Method: `scripts/measure_resources.sh 8 10` (8 × `kubectl top pods
--containers`, 10 s apart) while a load loop ran 60 × (register a user, `/ready`, one
`/search`). Rule: request ≈ measured peak; memory limit ≈ 2 × peak (OOM margin); CPU limit
≈ 4 × peak (over-limit CPU is throttled, not killed). Floors: 25m CPU request, 128Mi memory
limit for a Python service.

## Measurement 1 — 2026-12-02, k3d v5.9 (k3s v1.35) on Member 1's laptop, demo overlay

| pod/container | peak CPU (m) | peak memory (Mi) | set request | set limit | note |
|---|---|---|---|---|---|
| gateway | 156 | 129 | 150m / 128Mi | 600m / 256Mi | argon2 hashing on register dominates |
| kb | 925 | 372 | 900m / 384Mi | 2 / 768Mi | query embedding + rerank; **kb was empty**: re-measure with the snapshot loaded |
| tools | 117 | 61 | 100m / 64Mi | 500m / 128Mi | |
| scouts | 323 | 81 | 25m / 96Mi | 500m / 192Mi | CPU peak was the load generator's own `kubectl exec` in this pod, not the service |
| agentops | 5 | 63 | 25m / 64Mi | 250m / 128Mi | idle: no traces yet |
| postgres | 20 | 80 | 100m / 256Mi (kept) | 1 / 768Mi (kept) | **empty databases**: kept the starting values until re-measured with ~10k cards and HNSW queries |
| redis | 13 | 13 | 25m / 32Mi (kept) | 250m / 128Mi (kept) | limit must exceed `--maxmemory 96mb` |

Not yet measured (no image in the cluster at the time): `analyst`, `ui`, the `ingestion`
CronJob (2.3 GiB peak seen with `docker stats` on a 500-item batch before the chunker fix,
record 0006), and Member 2's services.

## To do before the report

Re-run on the dev cluster with the snapshot loaded and a few real Validate runs, then update
this table and the manifests in one commit.
