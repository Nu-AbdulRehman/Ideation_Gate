# Idea Generator with Go / No-Go

CS4032 SCD semester project. A multi-agent system that helps a student choose a project:
**Discover** proposes ideas that fit a profile, **Validate** returns GO / PIVOT / NO-GO /
INSUFFICIENT EVIDENCE with evidence, confidence and stability. Rules for contributors:
`CLAUDE.md`, `AGENTS.md`. Plans: `docs/plan/`. Decisions: `docs/decisions/`.

## Run it on Kubernetes (k3d)

Needs Docker, kubectl and k3d. On Windows, run the commands and `scripts/*.sh` from **Git Bash**
(PowerShell opens `.sh` files instead of running them). If Git Bash can't find `kubectl`, open a
new window or add Docker Desktop's `resources/bin` folder to `PATH`. From a clean clone:

```bash
cp .env.example .env                       # set POSTGRES_PASSWORD and JWT_SECRET (>= 32 chars)
k3d cluster create ideagate -p "8080:80@loadbalancer" --subnet 172.28.0.0/16   # fixed host IP for Ollama
scripts/build_images.sh "$(git rev-parse --short HEAD)"
k3d image import -c ideagate --mode direct $(docker images --format '{{.Repository}}:{{.Tag}}' | grep ":$(git rev-parse --short HEAD)$")
scripts/create_secrets.sh
scripts/deploy.sh demo "$(git rev-parse --short HEAD)"
scripts/seed_cluster.sh data/snapshot/kb.dump      # card snapshot (GitHub Release asset); --replace to reload a filled kb
curl localhost:8080/api/health
```

`scripts/netpol_test.sh` shows that only the M5 tools pod reaches the internet.
Images from GHCR instead of local builds: `scripts/deploy.sh demo <sha> ghcr.io/mth99910/` (the account Jenkins pushes with).

## Local development (docker-compose)

```bash
cp .env.example .env
docker compose up -d postgres redis
uv venv --python 3.12 .venv && uv pip install --python .venv -r requirements-dev.txt -e "libs[db]"
```

## Checks (same as CI)

```bash
ruff check . && scripts/ci_python.sh          # mypy + pytest per project (needs TEST_DATABASE_URL)
scripts/check_egress.sh
kubectl kustomize --load-restrictor LoadRestrictionsNone k8s/overlays/dev | kubeconform -strict -ignore-missing-schemas
```

## Data

```bash
python -m scouts --source hackernews --since 2025-06-01 --per-month-pages 2   # scouts image
python -m scouts --source github --max-pages 4 --since 2025-06-01
python -m ingestion run                                                  # in the ingestion image
scripts/export_snapshot.sh            # kb snapshot -> data/snapshot/kb.dump (release asset)
scripts/measure_resources.sh          # while driving load; copy the table into docs/report/resources.md (G§9.1)
```

## Repository layout

| Path | What |
|---|---|
| `libs/contracts` | the G§2 records, defined once (decision 0003) |
| `libs/common` | app factory (`/health`, `/ready`, `/metrics`), trace client, HTTP retry, SQL migrations |
| `services/<svc>` | one deployable unit per module, each with its own Dockerfile |
| `jobs/` | ingestion, fine-tuning, evaluation |
| `config/` | weights, thresholds, sources, models, budgets (become ConfigMaps) |
| `eval/` | retrieval queries and gate, labelled verdict set, results, baselines |
| `k8s/` | Kustomize base + `dev` / `demo` overlays, namespace `idea-validator` |
