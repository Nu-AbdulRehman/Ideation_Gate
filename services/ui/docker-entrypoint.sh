#!/bin/sh
# Runs from the nginx image's /docker-entrypoint.d before nginx starts (as uid 101).
# Writes /config.js from API_BASE_URL into /tmp (the image filesystem may be read-only).
set -eu
API_BASE_URL="${API_BASE_URL:-/api}"
# Only URL characters: the value lands inside a JS string literal.
case "$API_BASE_URL" in
  *[!A-Za-z0-9:/._~%-]*) echo "API_BASE_URL has characters outside a URL" >&2; exit 1 ;;
esac
mkdir -p /tmp/ui
printf 'window.APP_CONFIG = { apiBase: "%s" };\n' "$API_BASE_URL" > /tmp/ui/config.js
