"""M5 metrics (design §7). Labels are bounded: source/domain/model come from config."""

from prometheus_client import Counter

FETCH_TOTAL = Counter("fetch_total", "Fetches by outcome", ["source", "status"])
FETCH_CACHE_HITS = Counter("fetch_cache_hits_total", "Fetch cache hits", ["source"])
ROBOTS_DENIED = Counter("robots_denied_total", "Fetches refused by robots.txt", ["source"])
RATE_LIMITED = Counter("rate_limited_total", "Requests refused by a rate limit", ["domain"])
INJECTIONS_BLOCKED = Counter(
    "injections_blocked_total", "Injection sentences removed by the sanitiser", ["source"]
)
LLM_CALLS = Counter("llm_calls_total", "Hosted LLM calls", ["model", "status", "fallback"])
LLM_COST = Counter("llm_cost_usd_total", "Hosted LLM cost in USD", ["model"])
LLM_BACKUP = Counter("llm_backup_total", "Hosted calls moved to the backup provider",
                     ["provider"])
