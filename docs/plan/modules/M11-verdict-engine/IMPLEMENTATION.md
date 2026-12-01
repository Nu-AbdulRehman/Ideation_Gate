# M11 Verdict Engine — Implementation

Owner: **Member 2** · Branch `feat/m11-*` · **First thing on Tue night** (no dependencies)

## Files
```
services/verdict/src/engine/{gates.py, score.py, confidence.py, decide.py, sensitivity.py, whatif.py, challenge.py, config.py, types.py}
services/verdict/src/routes.py   config/verdict.yaml   tests/test_*.py
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | `config/verdict.yaml` + loader with validation | Tue 19:00 |
| 2 | Gates + weighted score + confidence + decision | Tue 19:30–21 |
| 3 | Sensitivity + flips | Tue 21–22 |
| 4 | What-if search + challenge apply | Tue 22–23 |
| 5 | FastAPI routes + Dockerfile + manifest (2 replicas dev, 1 demo) | Wed 09 |

## Tests (the bulk of the work)
- Each gate pass and fail, in order (an evidence failure wins over a feasibility failure).
- Edges: score exactly 70 → GO; 69.9 → PIVOT; exactly 50 → PIVOT; 49.9 → NO-GO; a floor-dim
  score exactly 1.5 → no breach; 1.4 → PIVOT even with score ≥ 70; confidence exactly 0.5 → passes, 0.49 → INSUFFICIENT_EVIDENCE.
- Learning dimension below floor does not breach (not in floor_dims).
- Duplicate gate with differentiation 3 passes, 2.9 fails.
- Worked example (70.5 / 69.87 BORDERLINE / 73.5 stable GO with ≈ 73.1).
- Sensitivity: 14 runs; weights still sum to 100 in each.
- What-if returns the smallest stable change; none possible → empty list with reason.
- Challenge: two accepted objections on one dimension → −1.0 max; third ignored.
- Determinism: same input twice → identical JSON bytes.
- Purity: a test that the package imports no `httpx`, `openai`, `ollama`, `torch`, `transformers`.
- Property test (hypothesis): verdict always one of four values; score within 0–100.

## Done when
- [ ] All tests green in the `unit` CI job; coverage of engine ≥ 95 %.
- [ ] Config in a ConfigMap; changing a threshold changes behaviour without a rebuild.

## Cut if late
Pairs search in what-if (singles only). Never cut any test listed above.
