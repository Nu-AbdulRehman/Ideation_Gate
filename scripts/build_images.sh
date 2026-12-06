#!/usr/bin/env bash
# Build one image per module, tagged <name>:<TAG> (never `latest`, G§4.4).
# Images whose Dockerfile copies libs/ build from the repo root (decision 0003);
# the rest build from their own folder.
# Usage: scripts/build_images.sh <TAG> [--scan] [--only svc1,svc2]
set -euo pipefail
cd "$(dirname "$0")/.."

TAG="${1:?usage: build_images.sh <TAG> [--scan] [--only a,b]}"; shift
SCAN=0; ONLY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --scan) SCAN=1 ;;
    --only) ONLY="$2"; shift ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
  shift
done

status=0
for df in services/*/Dockerfile jobs/*/Dockerfile; do
  [ -f "$df" ] || continue
  dir="$(dirname "$df")"; name="$(basename "$dir")"
  if [ -n "$ONLY" ] && [[ ",$ONLY," != *",$name,"* ]]; then continue; fi
  echo "::group::build $name"
  # Root context when the Dockerfile copies repo-root paths (decision 0003), else its own dir.
  if grep -qE '^COPY (libs|services|jobs|config|rubrics|prompts|eval)/' "$df"; then ctx="."; else ctx="$dir"; fi
  docker build -f "$df" -t "$name:$TAG" "$ctx"
  echo "::endgroup::"
  if [ "$SCAN" = 1 ]; then
    # --ignore-unfixed: a CRITICAL with no released fix can't be acted on; it is still
    # listed in the log. Fixed CRITICALs fail the build.
    trivy image --quiet --exit-code 1 --severity CRITICAL --ignore-unfixed "$name:$TAG" || status=1
  fi
done
exit $status
