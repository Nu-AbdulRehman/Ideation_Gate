# M14 Platform — Design

Status: DRAFT v1 · Sources: D§4 M14, D§6 item 3, G§4, G§8, G§9 · Owners: GitHub, Actions, Kubernetes **Member 1** (`Nu-AbdulRehman`); Jenkins **Member 2** (`MTH99910`)

## 1. Purpose
Build, test, ship and run the system: GitHub with protected branches, Actions on every PR,
Jenkins for delivery, one image per module, full Kubernetes deployment with rollout and rollback.

## 2. Git and GitHub
`main` and `dev` protected (PR only, required checks, 1 review, no force push). Feature →
`dev` → `main` (team decision record). Issue per task, PR template linking the issue,
Conventional Commits with module scope. Planned merge conflict on Tue night.

## 3. GitHub Actions (`.github/workflows/pr-checks.yml`, on PRs to dev and main)
| Job | Steps |
|---|---|
| lint | ruff check ., mypy services libs jobs |
| unit | pytest per service (verdict first), libs, jobs |
| ui | npm ci, vitest run |
| retrieval-gate | pytest eval/retrieval (uses the committed snapshot sample + baseline) |
| registry | scripts/check_registry.py |
| docker | matrix over changed services: docker build (multi-stage, non-root) → Trivy (CRITICAL fails) |
| manifests | kustomize build overlays/{dev,demo} \| kubeconform -strict |
Least-privilege `permissions: contents: read`. All jobs required on `main` and `dev`.

## 4. Jenkins (`Jenkinsfile`, on Member 2's PC)
Image `infra/jenkins/Dockerfile` (jenkins/jenkins:lts + docker CLI + kubectl + kustomize).
Credentials: `ghcr-token`, `kubeconfig-dev`. Triggers: SCM poll `H/2 * * * *` on `main`;
cron `H 2 * * *` nightly. Stages: Checkout → Build (changed services, tag `${GIT_COMMIT[0..6]}`)
→ Push (GHCR) → Deploy (`kustomize edit set image` + `kubectl apply -k overlays/dev`) →
Rollout (`kubectl rollout status` per deployment, timeout 180 s) → Smoke
(`scripts/smoke_test.sh`) → Eval (nightly only: apply eval Job, `check_eval.sh`). Failure
stops; nothing promoted.

## 5. Images
One per module (14 images ≥ 6). Python: `python:3.12-slim` pinned digest, multi-stage,
non-root `app`, `.dockerignore`. UI: `node:20-alpine` build → `nginxinc/nginx-unprivileged`.
Tagged by commit SHA, never `latest`.

## 6. Kubernetes (`k8s/`, Kustomize)
```
k8s/base/{namespace, <service>/(deployment, service), postgres, redis, jobs, cronjobs, netpol, ingress, hpa, configmaps (generator from config/*.yaml)}
k8s/overlays/dev   (Member 2's PC: replicas, Ollama host endpoint, CronJobs active)
k8s/overlays/demo  (Member 1's laptop: 1 replica each, CronJobs suspended, tight limits, Ollama host endpoint, models.yaml demo)
```
Namespace `idea-validator`. Every Deployment: liveness `/health`, readiness `/ready`,
requests/limits from `kubectl top`, `RollingUpdate maxUnavailable: 0, maxSurge: 1`,
`securityContext.runAsNonRoot: true`. HPA on gateway (CPU 70 %). Secrets created by
`scripts/create_secrets.sh` (db-credentials, jwt, source-keys, llm-keys, ghcr pull secret).
NetworkPolicy as in M5 design.

## 7. Demonstrations (screenshots)
Protected main + PR with checks; merge-conflict PR; green and failing Actions (a PR with a
deliberately failing verdict test, then fixed); green and failing Jenkins (a commit breaking
the smoke test, then reverted); all pods running; rollout (new SHA) and `kubectl rollout undo`;
NetworkPolicy test; measured requests/limits table.

## 8. Clusters
Dev/test: k3d on Member 2's PC (31 GB). Demo: k3d on Member 1's Windows laptop (WSL2, 7 GB
cap), pulled from GHCR, brought up from the README (`make demo-up`).
