# M3 Orchestrator — Implementation

Owner: **Member 2** · Branch `feat/m3-*`

## Files
```
services/orchestrator/src/
  machine.py          StateMachine base (states enum, transitions table, step(), persist hook)
  workflows/validate.py  workflows/discover.py  workflows/challenge.py  workflows/whatif.py
  budget.py  events.py  clarify_rules.py
  clients/ (kb, scouts, validators, verdict, ideation, critic, analyst, agentops)
  repositories/runs.py   routes/runs.py   config.py
tests/  cassettes/
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | Service from template; `StateMachine` base with persistence + transition trace | Wed 12–13 |
| 2 | Validate machine on stub clients (happy path) | Wed 13–16 |
| 3 | Budget guard + config + STOPPED_BUDGET test | Thu 09–10 |
| 4 | INTAKE + CLARIFY rules + WAIT_ANSWER resume | Thu 10–11 |
| 5 | EVIDENCE + on-demand scout + WAIT_APPROVAL resume | Thu 11–12 |
| 6 | Parallel SCORING with timeout/retry + FEATURES + VERDICT | Thu 12–13 |
| 7 | CHALLENGE + STABILITY + CARD persistence | Thu 15–16 (after M12 stub) |
| 8 | Discover machine with ≤3 rounds and prune | Fri 09–13 |
| 9 | Challenge and what-if runs; scorer cache reuse | Fri 17–19 |
| 10 | Behaviour tests with cassettes | Fri 17–20 |

## Tests (replay cassettes, no network, no sleep)
Validate happy path → verdict persisted; clarify asked only when a gate input is missing;
scorer invalid JSON twice → fallback path logged; scorer timeout → abstain; empty
evidence → INSUFFICIENT EVIDENCE; budget exceeded → STOPPED_BUDGET; deep search over
budget → WAIT_APPROVAL then decline continues; Discover stops at 3 rounds; defeated idea
dropped; what-if calls only changed scorers (count calls); restart resumes from persisted state.

## Done when
- [ ] Both workflows run on the cluster from the API; every transition visible in the trace.
- [ ] Budgets enforced and shown in the UI.
- [ ] All behaviour tests above green in CI.

## Cut if late
Discover validates only the top 3 survivors; demo config 2 rounds (cap stays 3).
