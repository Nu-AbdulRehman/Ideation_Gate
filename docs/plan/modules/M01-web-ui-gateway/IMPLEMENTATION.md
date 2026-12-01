# M1 Web UI and API Gateway — Implementation

Design: `DESIGN.md` · Schedule: `../../03-SCHEDULE.md`
Owners: gateway + UI shell **Member 1**; Validate/run/verdict/challenge/what-if UI **Member 2**.
Branches: `feat/m1-gateway-*`, `feat/m1-ui-*` → PR into `dev`, reviewed by the other member.

## Files
```
services/gateway/  src/... (see design §5)  tests/  Dockerfile  requirements.txt  .dockerignore
services/ui/       src/{api,components,pages,hooks}/  tests/  Dockerfile (node build → nginx)  docker-entrypoint.sh (writes config.js)
```

## Tasks (each ≤ 90 min)
| # | Task | Owner | When |
|---|---|---|---|
| 1 | Create gateway from service template; wire config, health, ready, metrics | M1 | Wed 09–12 (stub) |
| 2 | Auth routes + argon2 + JWT cookie + auth middleware; tests | M1 | Thu 19–20 |
| 3 | Profile GET/PUT with version bump; tests | M1 | Thu 20–21 |
| 4 | Run routes forwarding to M3; ownership checks; input rail call | M1 | Thu 21–22 |
| 5 | SSE endpoint reading Redis Stream with `Last-Event-ID`; test with fake stream | M1 | Thu 22–23 |
| 6 | Rate limit middleware (Redis token bucket) + 429 test | M1 | Thu 22–23 |
| 7 | Ideas, versions, compare routes | M1 | Fri 13–14 |
| 8 | UI scaffold: Vite + TS + router + API client + runtime `config.js` | M1 | Fri 13–14 |
| 9 | UI: Login, Register, Profile pages + tests | M1 | Fri 14–15 |
| 10 | UI: Discover page + ranked results; History + Compare | M1 | Fri 15–17 |
| 11 | UI: LiveRunPanel (EventSource) + test with mocked events | M1 | Fri 16–17 |
| 12 | UI: Validate page + clarifying question panel | M2 | Fri 13–14 |
| 13 | UI: VerdictCard (gates, scores, evidence links, weights, confidence, stability, INSUFFICIENT EVIDENCE) + tests | M2 | Fri 14–15:30 |
| 14 | UI: Challenge buttons + what-if list + Apply → v2; ApprovalModal + tests | M2 | Fri 15:30–17 |
| 15 | HPA manifest + Ingress; measure requests/limits | M1 | Fri 17–20 |

## Tests
- Gateway (pytest + httpx AsyncClient): register/login/logout; wrong password; profile
  version bump; 401/403 paths; 422 on oversize idea; 429 after burst; SSE emits events in
  order and resumes from `Last-Event-ID`; `/health` touches no dependency; `/ready` fails
  naming Redis when it is down.
- UI (Vitest + Testing Library): VerdictCard renders each verdict, BORDERLINE flips, gate
  failure reasons, INSUFFICIENT EVIDENCE "what was missing"; ApprovalModal calls approve and
  decline; ProfileForm validation; LiveRunPanel renders tool and cost events.

## Done when
- [ ] U1–U10 demonstrable in the browser on the cluster.
- [ ] No `localhost` in either image; UI reads `config.js`.
- [ ] Component tests run in the `ui` CI job; gateway tests in `unit`.
- [ ] HPA shows a target, requests/limits from `kubectl top`.
- [ ] Screenshots: profile, Discover results, verdict card, challenge, what-if v2, INSUFFICIENT EVIDENCE.

## Cut if late
Compare as a plain table; History without paging; no styling polish. Never cut the verdict
card contents or the approval modal.
