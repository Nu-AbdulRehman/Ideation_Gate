# M7 Niche and Trend Analyst — Implementation

Owner: **Member 1** · Branch `feat/m7-*`

## Files
```
services/analyst/src/{build/cluster.py, build/name.py, build/series.py, build/trend.py, build/gaps.py, routes/*.py, services/features.py, repositories/*.py, config.py}
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | Clustering + silhouette selection + c-TF-IDF | Thu 15–16 |
| 2 | Naming with cache + fallback | Thu 16–16:30 |
| 3 | Monthly series + trend labels | Thu 16:30–17:30 |
| 4 | Gap finder | Thu 17:30–18:30 |
| 5 | `/niches`, `/gaps`, `/features` endpoints; wire into M9 | Thu 18:30–19 |

## Tests
Fixed-seed clustering on a 60-card fixture is stable; slope labels for synthetic rising/flat
series; gaps only from complaints far from products; every gap has evidence ids that exist;
naming fallback used when the LLM fails.

## Done when
- [ ] Named niches, monthly series, gap list in the DB and served.
- [ ] Discover's NICHES step and M9 features use them.
- [ ] One niche trend chart screenshot for the report.

## Cut if late
Names from top terms only; fixed k = 40.
