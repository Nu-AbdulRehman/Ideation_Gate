-- M2 app database (G§2 Figure 1, M2 design §3). Applied by `python -m gateway.migrate`
-- (decision 0004). traces_index belongs to M13's own migration.

CREATE TABLE users (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email       text NOT NULL UNIQUE,
    pw_hash     text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE profiles (
    user_id          uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    version          int NOT NULL CHECK (version >= 1),
    skills           text[] NOT NULL DEFAULT '{}',
    hours_per_week   real NOT NULL,
    weeks_available  real NOT NULL,
    team_size        int NOT NULL,
    compute          text NOT NULL CHECK (compute IN ('laptop', 'free_gpu', 'paid')),
    goal             text NOT NULL CHECK (goal IN ('startup', 'portfolio', 'course_project')),
    interests        text[] NOT NULL DEFAULT '{}',
    updated_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ideas (
    id          text PRIMARY KEY,
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title       text NOT NULL,
    source      text NOT NULL CHECK (source IN ('own', 'generated')),
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ideas_user_idx ON ideas (user_id);

CREATE TABLE idea_versions (
    idea_id         text NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
    version         int NOT NULL CHECK (version >= 1),
    text            text NOT NULL,
    structured      jsonb,
    parent_version  int,
    change_applied  jsonb,
    created_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (idea_id, version)
);

-- The gateway creates the row (ownership); M3 moves state and fills result/pending/spent.
CREATE TABLE runs (
    id                text PRIMARY KEY,
    user_id           uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind              text NOT NULL CHECK (kind IN ('validate', 'discover', 'challenge', 'whatif')),
    idea_id           text REFERENCES ideas(id) ON DELETE CASCADE,
    version           int,
    state             text NOT NULL,
    budget            jsonb,
    spent             jsonb NOT NULL DEFAULT '{}',
    profile_version   int,
    result            jsonb,
    pending_question  jsonb,
    pending_approval  jsonb,
    cache_hit         boolean NOT NULL DEFAULT false,
    created_at        timestamptz NOT NULL DEFAULT now(),
    finished_at       timestamptz
);
CREATE INDEX runs_user_idx ON runs (user_id, created_at);

CREATE TABLE run_steps (
    run_id      text NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    step_id     int NOT NULL,
    state       text NOT NULL,
    agent       text,
    status      text NOT NULL,
    started_at  timestamptz NOT NULL DEFAULT now(),
    ended_at    timestamptz,
    PRIMARY KEY (run_id, step_id)
);

CREATE TABLE verdicts (
    id                  bigserial PRIMARY KEY,
    idea_id             text NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
    version             int NOT NULL,
    run_id              text,
    verdict             text NOT NULL
                        CHECK (verdict IN ('GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE')),
    stability           text CHECK (stability IN ('STABLE', 'BORDERLINE')),
    score               real,
    confidence          real,
    gates               jsonb,
    weights             jsonb,
    thresholds          jsonb,
    weakest_dimension   text,
    what_would_make_go  jsonb,
    sensitivity         jsonb,
    versions            jsonb,
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX verdicts_idea_idx ON verdicts (idea_id, version);

CREATE TABLE dimension_scores (
    verdict_id      bigint NOT NULL REFERENCES verdicts(id) ON DELETE CASCADE,
    dimension       text NOT NULL CHECK (dimension IN ('demand_pain', 'competition',
                        'differentiation', 'feasibility', 'risk', 'learning')),
    score           real,
    confidence      real NOT NULL,
    evidence_ids    text[] NOT NULL DEFAULT '{}',
    features        jsonb,
    reason          text,
    rubric_version  text NOT NULL,
    model           text NOT NULL,
    PRIMARY KEY (verdict_id, dimension)
);

CREATE TABLE approvals (
    id          text PRIMARY KEY,
    run_id      text NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    action      text NOT NULL,
    estimate    jsonb,
    decision    text CHECK (decision IN ('approve', 'decline')),
    decided_at  timestamptz
);

CREATE TABLE conversations (
    idea_id  text PRIMARY KEY REFERENCES ideas(id) ON DELETE CASCADE,
    turns    jsonb NOT NULL DEFAULT '[]'
);
