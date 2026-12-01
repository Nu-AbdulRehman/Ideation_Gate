# M14 Platform — Implementation

Owners: **Member 1** (GitHub, Actions, k8s, README) · **Member 2** (Jenkins, dev cluster host) · Branches `ci/*`, `chore/m14-*`

## Files
```
.github/workflows/pr-checks.yml   .github/pull_request_template.md   Jenkinsfile   infra/jenkins/Dockerfile
k8s/base/**  k8s/overlays/{dev,demo}/**   docker-compose.yml   .env.example   Makefile
scripts/{create_secrets.sh, smoke_test.sh, netpol_test.sh, push_images.sh, check_eval.sh, measure_resources.sh}
README.md   docs/report/resources.md
```

## Tasks
| # | Task | Owner | When |
|---|---|---|---|
| 1 | Repo, protection on main + dev, labels, issues, PR template | M1 | Tue |
| 2 | Merge-conflict exercise + screenshot | both | Tue |
| 3 | Service Dockerfile template + `.dockerignore` | M1 | Tue |
| 4 | `pr-checks.yml` all jobs; make them required | M1 | Wed 09–11 |
| 5 | Kustomize base + dev overlay for all stubs; NetworkPolicy | M1 | Wed 09–12 |
| 6 | k3d dev cluster on Member 2's PC; GHCR pull secret | M2 | Wed 20–21 |
| 7 | Jenkins image + Jenkinsfile + credentials + SCM polling; first green run | M2 | Wed 21–22 |
| 8 | Netpol test + all-pods screenshots | M1 | Wed 22–23 |
| 9 | HPA + measure requests/limits (`measure_resources.sh` under load) | M1 | Fri 17–18 |
| 10 | Rollout + rollback demo; failing Actions run | M1 | Fri 18–19 |
| 11 | Failing Jenkins run + nightly eval stage | M2 | Fri 19–20 |
| 12 | Demo overlay + README bring-up on the Windows laptop | M1 | Fri 20–21 |
| 13 | Final release dev → main; clean-clone README check | M1 | Sat 08–09:30 |

## Tests / checks
kubeconform on both overlays; smoke test hits every `/health`, registers a user and runs a
replayed Validate; netpol test script exits non-zero if a non-M5 pod reaches the internet.

## Done when
- [ ] Every screenshot in §7 of the design captured with a one-line caption.
- [ ] Jenkins deploys merged `main` to the dev cluster with a passing smoke test.
- [ ] README brings the demo up on the Windows laptop with a short list of commands.

## Cut if late
Trivy only on changed images (already); nightly eval stage runs the replay eval instead of live.
