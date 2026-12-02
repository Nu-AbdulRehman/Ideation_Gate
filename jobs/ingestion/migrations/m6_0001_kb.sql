-- Knowledge base schema (`kb` database): M4 raw items, M6i cards/chunks, M6 search, M7 niches.
-- Applied by `python -m ingestion migrate` (decision 0004). G§2 Figure 1, M6 design §2.
CREATE EXTENSION IF NOT EXISTS vector;

-- M4: what scouts bring in, before normalisation. Unique per source item (idempotent).
CREATE TABLE raw_items (
    source       text        NOT NULL,
    external_id  text        NOT NULL,
    kind         text        NOT NULL CHECK (kind IN ('launch', 'product', 'pain', 'feature_request')),
    url          text        NOT NULL,
    payload      jsonb       NOT NULL,
    fetched_at   timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz,
    PRIMARY KEY (source, external_id)
);
CREATE INDEX raw_items_unprocessed ON raw_items (source) WHERE processed_at IS NULL;

CREATE TABLE scout_state (
    scout      text PRIMARY KEY,
    cursor     jsonb       NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- One row per scout or ingestion run (feeds the M13 drift report).
CREATE TABLE ingestion_runs (
    run_id      text PRIMARY KEY,
    kind        text NOT NULL CHECK (kind IN ('scout', 'ingest', 'seed')),
    source      text,
    added       int  NOT NULL DEFAULT 0,
    merged      int  NOT NULL DEFAULT 0,
    dropped     int  NOT NULL DEFAULT 0,
    errors      int  NOT NULL DEFAULT 0,
    error       text,
    started_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);

-- M7 writes these.
CREATE TABLE niches (
    id          int PRIMARY KEY,
    name        text NOT NULL,
    size        int  NOT NULL,
    trend_label text,
    trend_slope double precision,
    centroid    vector(384),
    top_terms   text[] NOT NULL DEFAULT '{}',
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE niche_stats (
    niche_id int  NOT NULL REFERENCES niches (id) ON DELETE CASCADE,
    month    date NOT NULL,
    launches int  NOT NULL DEFAULT 0,
    mentions int  NOT NULL DEFAULT 0,
    PRIMARY KEY (niche_id, month)
);

CREATE TABLE gaps (
    id           text PRIMARY KEY,
    niche_id     int REFERENCES niches (id) ON DELETE CASCADE,
    title        text NOT NULL,
    evidence_ids text[] NOT NULL,
    n_sources    int NOT NULL,
    n_platforms  int NOT NULL,
    strength     double precision NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now()
);

-- M6i writes cards and chunks; M6 serves them. Card ids are stable: card_ + sha1(url)[:8+].
CREATE TABLE cards (
    id           text PRIMARY KEY,
    name         text NOT NULL,
    summary      text NOT NULL DEFAULT '',
    problem      text NOT NULL DEFAULT '',
    customer     text NOT NULL DEFAULT '',
    niche_tags   text[] NOT NULL DEFAULT '{}',
    stage        text NOT NULL DEFAULT 'unknown',
    funding_usd  bigint,
    source       text NOT NULL,
    url          text NOT NULL UNIQUE,
    published_at date,
    fetched_at   timestamptz NOT NULL,
    text         text NOT NULL DEFAULT '',
    is_product   boolean NOT NULL DEFAULT false,
    is_complaint boolean NOT NULL DEFAULT false,
    niche_id     int,
    external_key text NOT NULL UNIQUE,         -- source:external_id of the raw item
    embedding    vector(384),                  -- card-level (mean of chunks): dedupe, /similar, M7
    updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX cards_source ON cards (source);
CREATE INDEX cards_niche ON cards (niche_id);
CREATE INDEX cards_embedding ON cards USING hnsw (embedding vector_cosine_ops);

CREATE TABLE card_sources (
    card_id    text NOT NULL REFERENCES cards (id) ON DELETE CASCADE,
    platform   text NOT NULL,
    url        text NOT NULL,
    fetched_at timestamptz NOT NULL,
    PRIMARY KEY (card_id, url)
);

-- Every chunk keeps its card_id (D§4 M6i, G§12). chunk_id = card_id#cN = the evidence id.
CREATE TABLE chunks (
    chunk_id     text PRIMARY KEY,
    card_id      text NOT NULL REFERENCES cards (id) ON DELETE CASCADE,
    ord          int  NOT NULL,
    text         text NOT NULL,
    embedding    vector(384) NOT NULL,
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    source       text NOT NULL,
    published_at date,
    niche_id     int,
    is_complaint boolean NOT NULL DEFAULT false,
    CHECK (chunk_id LIKE card_id || '#c%')
);
CREATE INDEX chunks_card ON chunks (card_id);
CREATE INDEX chunks_source ON chunks (source);
CREATE INDEX chunks_published ON chunks (published_at);
CREATE INDEX chunks_niche ON chunks (niche_id);
CREATE INDEX chunks_tsv ON chunks USING gin (tsv);
CREATE INDEX chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);

-- index_ver bumps after each ingestion so search cache keys can't serve stale results.
CREATE TABLE kb_meta (
    key   text PRIMARY KEY,
    value text NOT NULL
);
INSERT INTO kb_meta (key, value) VALUES ('index_ver', '0');
