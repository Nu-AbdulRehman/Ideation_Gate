# M4 Scout agents — Implementation

Owner: **Member 1** · Branch `feat/m4-*`

## Files
```
services/scouts/src/{cli.py, base.py, hn.py, github.py, producthunt.py, reddit.py, routes.py, repositories/raw_items.py, config.py}
k8s/base/scouts/{deployment.yaml, cronjob-hn.yaml, cronjob-github.yaml, cronjob-ph.yaml}
tests/fixtures/*.json (recorded API pages)
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | `Scout` base: paginate, checkpoint, call M5, upsert raw_items, record run | Wed 12–13 |
| 2 | HN scout (show_hn, ask_hn + comments) | Wed 13–14 |
| 3 | GitHub scout (repos by topic, enhancement issues) | Wed 14–15 |
| 4 | Product Hunt scout (GraphQL) | Wed 15–16 |
| 5 | Run initial load; target ≥ 2,500 raw items across 3 sources | Wed 16–20 (background) |
| 6 | `/scout` on-demand endpoint + CronJobs | Thu 09 (30 min) |

## Tests
Recorded pages: pagination stops at cap; duplicate external_id not inserted twice; 429 →
back-off then success; source error recorded, others continue; empty page ends cleanly;
scouts never import `httpx` against external hosts (only the M5 client).

## Done when
- [ ] ≥ 3 sources producing raw items; counts per source logged.
- [ ] CronJobs present (suspended in demo); on-demand scout works from Validate.
- [ ] NetworkPolicy test shows scouts cannot reach the internet directly.

## Cut if late
Skip HN comments (titles + text only); Reddit stays unused.
