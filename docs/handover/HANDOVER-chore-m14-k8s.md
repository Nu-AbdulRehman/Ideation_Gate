# Handover — Member 1 stack (2026-12-02)

Covers every unmerged Member 1 branch, because they stack. Delete this file in the merge
commit of the last one.

## Position: PRs into `dev`, merge in this order (each was branched from the one before)

| PR | Branch | Module | State |
|---|---|---|---|
| #4 | `chore/m14-foundation` | libs/contracts, libs/common, compose, CI | green |
| #6 | `feat/m5-tool-layer` | M5 `/fetch`, `/llm` | green |
| #8 | `feat/m4-scouts` | M4 + kb schema | green |
| #17 | `feat/m4-hn-backfill` | HN month-spread backfill | green (off #8, independent of #14+) |
| #14 | `feat/m6i-ingestion` | M6i | green |
| #16 | `feat/m6-kb` | M6 search + retrieval harness | green |
| #19 | `feat/m7-analyst` | M7 | green |
| #23 | `chore/m14-k8s` | k8s base/overlays, scripts | verified on k3d |
| #10 | `feat/m13-agentops` | M13 (off #6) | green |
| #12 | `feat/m1-gateway` | M1 gateway + M2 (off #6) | green |
| #21 | `feat/m1-ui-shell` | M1 UI shell (off #12) | check CI |

Once a lower PR merges, GitHub shrinks the next diff. `docs/AI-USAGE.md` conflicts are
append-only: keep both sides. **Never force-push** (blocked here anyway); merge instead.

## Green

Unit tests for libs, tools, scouts, ingestion, kb, analyst, gateway, agentops, ui; lint,
mypy, egress check, image builds + Trivy, kubeconform. Deployed on k3d: all pods ready,
`scripts/netpol_test.sh` passes (only tools reaches the internet).

## Half-done / needs a person

1. **Branch protection** on `main` and `dev` (G§4.2) was not applied: the API call was
   refused by the session's permission rules. Command is in the session summary.
2. **Third source:** Product Hunt scout is written and tested but needs a developer token
   in `.env` (`PRODUCTHUNT_TOKEN`) → `scripts/create_secrets.sh`. Until then cards come from
   HN + GitHub only (D§4 M6i needs ≥ 3 sources).
3. **Retrieval queries:** `eval/retrieval/queries.yaml`, ≥ 20, written by hand by both
   members (README in that folder). The CI gate activates when the file exists.
4. **Snapshot:** `scripts/export_snapshot.sh` → upload `data/snapshot/kb.dump` as a Release
   asset.
5. **Member 2's services** in `k8s/base` (verdict after #2, then orchestrator, ideation,
   validators, scorer, critic). Model-client pods carry `llm-client: "true"`. The demo
   overlay already has the Ollama host rule (`k8s/overlays/demo/ollama.yaml`). The dev
   overlay needs the same file with Member 2's host IP in place of 172.28.0.1.
6. **Re-measure** kb and postgres resources with data loaded (`docs/report/resources.md`).
7. **Deferred to Member 2's work:** M13 replay re-run and eval harness (need M3 and the
   labelled set); gateway ↔ M3/M12 integration test; UI Validate/verdict screens.

## Literal next command

```bash
git fetch && gh pr list --state open    # review + merge order above
```

## What will bite

- `kubectl apply -k` fails on the ConfigMaps (files outside the folder): use
  `scripts/deploy.sh` or `kubectl kustomize --load-restrictor LoadRestrictionsNone`.
- Evidence ids contain `#`: URL-encode as `%23` in `GET /evidence/{id}`, or use
  `POST /evidence/batch`.
- psycopg async on Windows needs the selector event loop (tests set it; CI is Linux).
- HN monthly counts are sampled (fixed pages per month): M7 trends use shares, not counts.
