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

**Docker socket.** `run.sh` mounts `/var/run/docker.sock`, so a pipeline step can start any
container on the host: Jenkins here is root on this machine. Run it only on the dev PC, and
keep `admin` signup off (`casc.yaml`).

**Secrets.** `run.sh` writes the four values as files under `~/.config/ideagate/jenkins-secrets`
(mode 700/600; the container's `jenkins` user is uid 1000, so on a host user with another uid run `chown` on that folder or the credentials won't load) and mounts that folder read-only at `/run/secrets`; JCasC resolves `${GHCR_TOKEN}`
and the rest from there, so they are not in `docker inspect` or in the environment of a build step.

**Image pulls.** The `Deploy` stage creates a `ghcr-pull` docker-registry secret from the
`ghcr-token` credential. The `dev` overlay must list it under `imagePullSecrets` (Member 1's
`k8s/`), or the packages must be made public, which needs a decision record.

**Rollback.** If Deploy, Rollout or Smoke fails, that stage's `post { failure }` runs
`kubectl rollout undo` on the Deployments that already run this build's image. A failure before
anything was applied (a missing secret) leaves the running version alone.
