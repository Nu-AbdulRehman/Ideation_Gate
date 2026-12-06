#!/usr/bin/env bash
# Start Jenkins in Docker on this machine (M14 design §4). It needs the host's Docker socket
# (to build) and a kubeconfig that reaches the k3d cluster from inside the container.
# Secrets are read from the environment or ~/.config/ideagate/jenkins.env, never from git.
# Usage: infra/jenkins/run.sh      then open http://localhost:8081  (user: admin)
set -euo pipefail
cd "$(dirname "$0")"
ENVFILE="${JENKINS_ENV:-$HOME/.config/ideagate/jenkins.env}"
[ -f "$ENVFILE" ] && { set -a; . "$ENVFILE"; set +a; }
: "${JENKINS_ADMIN_PASSWORD:?set JENKINS_ADMIN_PASSWORD}"
: "${GHCR_USER:?set GHCR_USER}" "${GHCR_TOKEN:?set GHCR_TOKEN (PAT with write:packages)}"
CLUSTER="${K3D_CLUSTER:-ideagate}"
# k3d writes a kubeconfig with the host's random API port. Inside the k3d network the load
# balancer listens on 6443, so rewrite host and port.
KUBECONFIG_B64=$(k3d kubeconfig get "$CLUSTER" \
  | sed -E "s#https://(0\.0\.0\.0|127\.0\.0\.1|localhost):[0-9]+#https://k3d-$CLUSTER-serverlb:6443#" \
  | base64 -w0)
# Secrets go in as files under /run/secrets (JCasC reads ${NAME} from there), not as container
# environment: `docker inspect` and every build step's environment would show them (§1.1).
SECRETS_DIR="${JENKINS_SECRETS_DIR:-$HOME/.config/ideagate/jenkins-secrets}"
install -d -m 700 "$SECRETS_DIR"
umask 077
printf %s "$JENKINS_ADMIN_PASSWORD" > "$SECRETS_DIR/JENKINS_ADMIN_PASSWORD"
printf %s "$GHCR_USER" > "$SECRETS_DIR/GHCR_USER"
printf %s "$GHCR_TOKEN" > "$SECRETS_DIR/GHCR_TOKEN"
printf %s "$KUBECONFIG_B64" > "$SECRETS_DIR/KUBECONFIG_B64"
docker build -t ideagate-jenkins:lts .
docker rm -f jenkins >/dev/null 2>&1 || true
docker run -d --name jenkins --restart unless-stopped -p 8081:8080 \
  --network "k3d-$CLUSTER" --group-add "$(getent group docker | cut -d: -f3)" \
  -v /var/run/docker.sock:/var/run/docker.sock -v jenkins_home:/var/jenkins_home \
  -v "$SECRETS_DIR":/run/secrets:ro \
  ${JOB_BRANCH:+-e JOB_BRANCH="$JOB_BRANCH"} \
  ideagate-jenkins:lts
echo "Jenkins starting on http://localhost:8081"
