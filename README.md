# Idea Generator with Go / No-Go

CS4032 SCD semester project. A multi-agent system that helps a student choose a project:
**Discover** proposes ideas that fit a profile, **Validate** returns GO / PIVOT / NO-GO /
INSUFFICIENT EVIDENCE with evidence, confidence and stability. Rules for contributors:
`CLAUDE.md`, `AGENTS.md`. Plans: `docs/plan/`. Decisions: `docs/decisions/`.

## Local development (docker-compose)

```bash
cp .env.example .env            # fill in values; .env is never committed
docker compose up -d postgres redis
uv venv --python 3.12 .venv && uv pip install --python .venv -r requirements-dev.txt -e "libs[db]"
```

## Checks (same as CI)

```bash
ruff check . && mypy libs services
pytest libs
```

## Repository layout

| Path | What |
|---|---|
| `libs/contracts` | the G§2 records, defined once (decision 0003) |
| `libs/common` | app factory (`/health`, `/ready`, `/metrics`), trace client, HTTP retry, SQL migrations |
| `services/<svc>` | one deployable unit per module, each with its own Dockerfile |
| `jobs/` | ingestion, fine-tuning, evaluation |
| `config/` | weights, thresholds, sources, models, budgets (become ConfigMaps) |
| `k8s/` | Kustomize base + overlays, namespace `idea-validator` |
