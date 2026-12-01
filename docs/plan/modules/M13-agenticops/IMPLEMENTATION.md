# M13 AgenticOps — Implementation

Owner: **Member 1** (labelled set shared with Member 2) · Branch `feat/m13-*`

## Files
```
libs/common/trace.py   services/agentops/src/{routes/trace.py, routes/dashboard.py, routes/registry.py, routes/drift.py, replay.py, summary.py, templates/dashboard.html}
jobs/evaluation/{run_eval.py, confusion.py, behaviour_checks.py}   eval/labelled/verdict_set.yaml   eval/baselines/verdict.json
scripts/{check_registry.py, check_eval.sh}   k8s/base/agentops/  k8s/base/jobs/eval-job.yaml
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | TraceClient in libs/common (Tue skeleton) | Tue |
| 2 | `/trace` + JSONL + traces_index + run tree | Fri 09–10:30 |
| 3 | Replay command | Fri 10:30–11:30 |
| 4 | Summary + dashboard page | Fri 11:30–13 |
| 5 | Registry endpoint + CI check | Fri 17–17:30 |
| 6 | Eval harness Job + confusion matrix + behaviour checks | Fri 17:30–19 |
| 7 | Drift report | Fri 19–20 |
| 8 | Labelled set (both, independently) + before/after matrices with Member 2 | Fri 21–23 |

## Tests
Trace batch flushes on size and time; a trace outage doesn't fail a run; replay reproduces a
recorded verdict; registry check fails on an edited v1 file; confusion matrix on a toy set;
PSI computation.

## Done when
- [ ] Every run has a full trace tree; screenshot.
- [ ] Dashboard shows the six G§7 numbers; screenshot.
- [ ] Eval Job runs on the cluster and from Jenkins nightly; before/after matrices in the report.
- [ ] Drift report produced after an ingestion; screenshot.

## Cut if late
Dashboard with four charts; drift without PSI (distribution table only).
