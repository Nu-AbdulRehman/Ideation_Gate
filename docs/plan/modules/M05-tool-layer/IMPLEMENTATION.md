# M5 Tool Layer — Implementation

Owner: **Member 1** · Branch `feat/m5-*`

## Files
```
services/tools/src/{routes/fetch.py, routes/llm.py, services/allowlist.py, robots.py, ratelimit.py, cache.py, sanitiser.py, credentials.py, groq_client.py, config.py}
config/sources.yaml (allow_domains, rate_limits, topics)   config/models.yaml (Groq ids, prices)
k8s/base/tools/   k8s/base/netpol/{default-deny.yaml, allow-dns.yaml, allow-intra.yaml, allow-internet-tools.yaml, allow-ollama-host.yaml}
scripts/create_secrets.sh (source-keys, llm-keys from local env; never committed)
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | NetworkPolicies + netpol test script `scripts/netpol_test.sh` | Wed 09–12 |
| 2 | `/fetch`: allow-list, robots, rate limit, cache, credentials | Wed 12–13:30 |
| 3 | Sanitiser + pattern tests + metric | Wed 13:30–14:30 |
| 4 | `/llm` Groq passthrough with budget, rate limit, cost, trace | Wed (B needs it Thu; 1 h) |
| 5 | Secrets script; `.env.example` names | Wed |

## Tests
Domain not allowed → 403; robots disallow (fixture robots.txt) → 403; second fetch is a
cache hit; token bucket returns 429 after burst; poisoned page fixture → injection lines
removed and counted; `/llm` 429 from Groq (mocked) → back-off then success; key never in
logs (assert on captured log output).

## Done when
- [ ] Only `tools` reaches the internet (screenshot of the netpol test).
- [ ] All scouts and Groq calls go through M5 (grep CI check: no external hosts in other services).
- [ ] Metrics exported; blocked injections visible on the dashboard.

## Cut if late
robots cache in memory instead of Redis.
