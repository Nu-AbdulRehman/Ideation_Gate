-- M13 per-run trace aggregates (G§2 Figure 1 `traces_index`). Applied into the `app`
-- database by `python -m agentops.migrate` (decision 0004).
CREATE TABLE IF NOT EXISTS traces_index (
    run_id      text PRIMARY KEY,
    n_steps     int NOT NULL DEFAULT 0,
    cost_usd    double precision NOT NULL DEFAULT 0,
    latency_ms  double precision NOT NULL DEFAULT 0,
    tokens_in   bigint NOT NULL DEFAULT 0,
    tokens_out  bigint NOT NULL DEFAULT 0,
    fallbacks   int NOT NULL DEFAULT 0,
    cache_hits  int NOT NULL DEFAULT 0,
    errors      int NOT NULL DEFAULT 0,
    status      text NOT NULL DEFAULT 'running',
    first_ts    timestamptz,
    last_ts     timestamptz
);
CREATE INDEX IF NOT EXISTS traces_index_last_ts ON traces_index (last_ts);
