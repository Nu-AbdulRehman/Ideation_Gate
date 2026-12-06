# M5 Tool Layer — Design

Status: DRAFT v1 · Sources: D§4 M5, G§5, G§9.3 · Owner: **Member 1** (`Nu-AbdulRehman`)

## 1. Purpose
The single controlled exit to the internet. Every outbound request in the system (scouts,
Groq calls) goes through here, so allow-listing, robots.txt, rate limits, caching,
credentials and sanitising are enforced in one place.

## 2. API
| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/fetch` | `{url, method=GET, params?, json?, source, run_id?, purpose}` | `{status, content_type, body (sanitised), cached, sanitised_count, fetched_at}` |
| POST | `/llm` | `{role, model, messages, response_format?, run_id}` | OpenAI-style completion + `{tokens_in, tokens_out, cost_usd}` |

## 3. `/fetch` pipeline
1. **Allow-list**: host must match `config/sources.yaml: allow_domains` → else 403 `domain_not_allowed`.
2. **robots.txt**: `urllib.robotparser` per host, cached 24 h in Redis; disallowed → 403 `robots_disallow`.
   API hosts without robots rules are allowed.
3. **Budget**: if `run_id`, ask M3 budget via header-propagated counters (pages) → 429 `budget`.
4. **Rate limit**: Redis token bucket per domain (`rate_limits` in config) → wait up to 2 s, else 429.
5. **Cache**: `fetch:{sha(url+params)}` hit → return with `cached: true`.
6. **Request**: httpx, timeout 15 s, `User-Agent: IdeaValidatorBot/1.0 (+<repo url>)`,
   credentials added per domain from Secret `source-keys` (GitHub token, PH token, Reddit).
7. **Sanitise** text fields (see §4), then cache and return.

## 4. Sanitiser
- Strip HTML tags, scripts, styles; normalise whitespace; truncate fields (10 KB).
- Remove sentences matching injection patterns (case-insensitive): `ignore (all|any|the)?
  (previous|above|prior) (instructions|prompts)`, `disregard .* instructions`, `you are now`,
  `act as`, `system prompt`, `<\|im_start\|>`, `\[INST\]`, `### (system|assistant)`,
  `respond only with`, `begin (new )?instructions`.
- Count removals → `injections_blocked_total{source}`; mark `sanitised_count`.
- Downstream rule (M12, prompts): evidence still goes into delimited data blocks; the
  sanitiser is a first layer, not the only one.

## 5. `/llm` (Gemini, Groq as backup: decision 0015)
Per-run budget check once; then `hosted_provider` (Gemini), and `backup_provider` (Groq) once
if the first has no key, is rate-limited, errors or times out. Adds `Authorization` from Secret
`llm-keys`; token bucket set under each provider's free-tier RPM, with a bounded queue
(`max_rate_wait_seconds`); back-off on 429 honouring `retry-after`; cost from
`config/models.yaml` price table; trace record (`kind=llm_call`, `fallback` flag passed by
caller). Used for the agents' primary at the demo and the scorer's fallback.

## 6. NetworkPolicy
Pods labelled `egress: internet` (only `tools`) may reach `0.0.0.0/0:443`. All others:
default-deny egress + DNS + intra-namespace (+ Ollama host:11434 for `llm-client: "true"`).
Test: `kubectl exec deploy/kb -- curl -m 5 https://example.com` fails;
`kubectl exec deploy/tools -- curl -m 5 https://example.com` succeeds.

## 7. Metrics
`fetch_total{source,status}`, `fetch_cache_hits_total{source}`, `robots_denied_total`,
`rate_limited_total{domain}`, `injections_blocked_total{source}`, `llm_calls_total{model,status}`,
`llm_cost_usd_total{model}`.
