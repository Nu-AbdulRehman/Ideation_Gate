# Jenkins (delivery, G§8.2)

Runs on the dev machine, in Docker, next to the k3d cluster. It polls `main` every 2 minutes,
builds one image per module, pushes them to GHCR tagged with the commit, deploys the `dev`
overlay, waits for every rollout and runs the smoke test. The nightly build adds the retrieval
drift check. A failing stage stops the run; nothing is promoted (CLAUDE.md §1.18).

```
mkdir -p ~/.config/ideagate && cat > ~/.config/ideagate/jenkins.env <<'ENV'
JENKINS_ADMIN_PASSWORD=...        # choose one
GHCR_USER=<github login>
GHCR_TOKEN=<PAT with write:packages>
ENV
chmod 600 ~/.config/ideagate/jenkins.env
infra/jenkins/run.sh              # http://localhost:8081, user admin
```

The secrets live only in that file and in the running container's credential store (`ghcr-token`,
`kubeconfig-dev`); `casc.yaml` holds names, never values. Images pushed to GHCR are private
until made public; the cluster pulls them with `scripts/deploy.sh dev <sha> ghcr.io/<owner>/`.
