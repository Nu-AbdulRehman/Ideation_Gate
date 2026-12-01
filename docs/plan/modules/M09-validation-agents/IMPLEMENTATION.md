# M9 Validation agents — Implementation

Owner: **Member 2** · Branch `feat/m9-*`

## Files
```
services/validators/src/{routes.py, scorers/{demand.py, compdiff.py, feasibility.py, risk.py}, features.py, evidence.py, clients/{kb,analyst,scorer}.py, config.py}
rubrics/{demand_pain,competition,differentiation,feasibility,risk,learning}@v1.yaml
config/effort.yaml   tests/cassettes/
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | Six rubric files v1 | Tue night |
| 2 | Scorer framework + abstain rule + id filtering | Wed 12–13 |
| 3 | Four scorers with features (M7 stubbed) | Wed 13–16 |
| 4 | Replace stubs with real M6/M7 features | Thu 19 (after M7) |
| 5 | Record cassettes for tests | Thu |

## Tests
Abstain when no evidence; invented ids dropped; effort/available hours computed correctly for
sample profiles; risk flags only from taxonomy; duplicate candidate set when similarity high;
features deterministic for fixed inputs.

## Done when
- [ ] Four scorers in parallel produce six DimensionScores with evidence ids on the cluster.
- [ ] Rubric versions recorded in every score.

## Cut if late
Risk scorer uses keyword features + model only (no platform dependency count).
