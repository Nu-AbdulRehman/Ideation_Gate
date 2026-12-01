# M8 Idea Generator agents — Implementation

Owner: **Member 2** · Branch `feat/m8-*`

## Files
```
services/ideation/src/{routes.py, agents/ideator.py, agents/gap_analyst.py, agents/skeptic.py, filters.py, prompts_loader.py, config.py}
prompts/{ideator@v1.md, gap_analyst@v1.md, skeptic@v1.md}   tests/cassettes/
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | Prompts v1 + output schemas | Fri 09–10 |
| 2 | Agent endpoints using LLMClient + validation + id filtering | Fri 10–11 |
| 3 | Code filters (no gap evidence, renamed copy, effort) | Fri 11–12 |
| 4 | Wire into M3 Discover loop; record cassettes | Fri 12–13 |

## Tests (replay)
Invented ids removed; idea without gap evidence dropped; near-clone dropped; over-effort idea
dropped; high-severity accepted objection defeats an idea; invalid JSON → retry → fallback;
prompt file version recorded in the trace.

## Done when
- [ ] Discover returns ranked ideas with verdicts, each citing gap evidence (U2).
- [ ] Debate never exceeds 3 rounds; defeated ideas shown as dropped in the trace.

## Cut if late
Gap Analyst merged into the Ideator prompt (still a separate trace step).
