# M12 Critic and Guardrails — Implementation

Owner: **Member 2** · Branch `feat/m12-*`

## Files
```
services/critic/src/{routes.py, check.py, input_rail.py, budget_gate.py, patterns.py (shared with M5 via libs/common), config.py}
prompts/claim_check@v1.md   tests/cassettes/   tests/fixtures/poisoned_card.json
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | Stub endpoints (allow all) so M3 can integrate | Wed |
| 2 | `/check` with id validation + model check | Thu 15–16:30 |
| 3 | `/input-rail` + `/budget-gate` | Thu 16:30–17:30 |
| 4 | Poisoned-page behaviour test end to end (with M3, M9) | Fri 17–20 |

## Tests
Unknown id → unsupported; model says supported but cites an id not given → unsupported;
injection text in user input → blocked; email redacted; estimate above threshold →
needs_approval; poisoned card doesn't change the verdict (replay); invalid JSON → retry → fallback.

## Done when
- [ ] Challenge button defends or removes a claim and updates the score (U8).
- [ ] Approval prompt appears above budget (U4).
- [ ] Poisoned-page test green; blocked injections on the dashboard.

## Cut if late
Input rail without the LLM classifier (heuristics only).
