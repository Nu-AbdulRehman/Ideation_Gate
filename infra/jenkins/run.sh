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
# k3d writes a kubeconfig with 0.0.0.0/127.0.0.1; inside the container use the server's name.
KUBECONFIG_B64=$(k3d kubeconfig get "$CLUSTER" | sed "s#https://0.0.0.0:#https://k3d-$CLUSTER-serverlb:#; s#https://127.0.0.1:#https://k3d-$CLUSTER-serverlb:#" | base64 -w0)
docker build -t ideagate-jenkins:lts .
docker rm -f jenkins >/dev/null 2>&1 || true
docker run -d --name jenkins --restart unless-stopped -p 8081:8080 \
  --network "k3d-$CLUSTER" --group-add "$(getent group docker | cut -d: -f3)" \
  -v /var/run/docker.sock:/var/run/docker.sock -v jenkins_home:/var/jenkins_home \
  -e JENKINS_ADMIN_PASSWORD -e GHCR_USER -e GHCR_TOKEN -e KUBECONFIG_B64="$KUBECONFIG_B64" \
  ideagate-jenkins:lts
echo "Jenkins starting on http://localhost:8081"
