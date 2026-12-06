#!/usr/bin/env bash
# Create the cluster Secrets from the environment (or .env), never from a committed file
# (CLAUDE.md §1.1). Re-running updates them. Usage: scripts/create_secrets.sh
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then set -a; . ./.env; set +a; fi
: "${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD}"
: "${JWT_SECRET:?set JWT_SECRET (>= 32 bytes)}"
NS=idea-validator
kubectl get ns "$NS" >/dev/null 2>&1 || kubectl create ns "$NS"
apply() { kubectl create secret generic "$@" -n "$NS" --dry-run=client -o yaml | kubectl apply -f -; }
apply db-credentials \
  --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  --from-literal=APP_DATABASE_URL="postgresql://ideagate:${POSTGRES_PASSWORD}@postgres:5432/app" \
  --from-literal=KB_DATABASE_URL="postgresql://ideagate:${POSTGRES_PASSWORD}@postgres:5432/kb"
apply jwt --from-literal=JWT_SECRET="$JWT_SECRET"
# Optional keys: only the tools pod mounts these (M5 is the only exit to the internet).
apply source-keys --from-literal=GITHUB_TOKEN="${GITHUB_TOKEN:-}" \
  --from-literal=PRODUCTHUNT_TOKEN="${PRODUCTHUNT_TOKEN:-}"
apply llm-keys --from-literal=GROQ_API_KEY="${GROQ_API_KEY:-}" \
  --from-literal=GEMINI_API_KEY="${GEMINI_API_KEY:-}"
echo "secrets applied in $NS (values not printed)"
