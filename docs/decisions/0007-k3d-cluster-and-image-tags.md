# 0007 — Local cluster: k3d, and how images get their tag

| | |
|---|---|
| **Title** | Which local Kubernetes runs the system, and how manifests pin images |
| **Status** | DECIDED (Member 1, 2026-12-02), measured on Member 1's laptop |
| **Context** | G§4.3/G§9.3: the cluster's network plugin must enforce NetworkPolicy, and only M5 may reach the internet. G§4.4: images tagged by commit SHA, never `latest`. Two machines: Member 2's PC (dev/test, Jenkins) and Member 1's 11 GB laptop (demo). |
| **Options** | Cluster: (1) k3d (k3s: built-in NetworkPolicy controller, metrics-server, Traefik). (2) kind + Calico. (3) minikube `--cni=calico`. Tags: (a) `kustomize edit set image` per service in CI; (b) base images `ideagate/<svc>:unset`, rewritten to `<registry><svc>:<sha>` by `scripts/deploy.sh` at apply time. |
| **Decision** | (1) and (b). |
| **Why** | Measured on k3d v5.9 / k3s v1.35 with the base manifests: `scripts/netpol_test.sh` showed kb, gateway, scouts and agentops blocked from https://example.com and tools reaching it, so k3s enforces NetworkPolicy with no extra CNI. metrics-server came built in (`kubectl top` worked for the resources table) and Traefik serves the Ingress. (2) and (3) need a CNI install and an ingress controller: more moving parts on an 11 GB laptop. For tags, (a) needs the `kustomize` binary and edits files in the workspace; (b) is one `sed` over the rendered output, refuses `latest`/`unset`, and the same script serves local (`k3d image import`) and GHCR. |
| **Cost** | The Ingress uses a Traefik `Middleware` CRD to strip `/api` (k3s-specific). `kubectl apply -k` can't be used directly because the ConfigMaps read `config/*.yaml` from the repo root (`--load-restrictor LoadRestrictionsNone` in deploy.sh and CI). |
| **AI use** | Drafted with Claude Code (`ponytail`) after the measured netpol test; accepted. |
