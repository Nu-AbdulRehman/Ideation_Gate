#!/usr/bin/env bash
# Type-check and test every Python project (libs, services/*, jobs/*, rubrics) in its own venv,
# with its own runtime pins (G§8.1). Used by the `unit` CI job and locally.
# Usage: scripts/ci_python.sh [project-dir ...]   (default: all projects)
set -euo pipefail
cd "$(dirname "$0")/.."

projects=("$@")
if [ ${#projects[@]} -eq 0 ]; then
  for d in libs services/* jobs/* rubrics; do
    [ -f "$d/pyproject.toml" ] && projects+=("$d")
  done
fi

status=0
for d in "${projects[@]}"; do
  echo "::group::$d"
  venv="/tmp/venv-$(echo "$d" | tr '/' '-')"
  uv venv -q --python 3.12 "$venv"
  py="$venv/bin/python"
  [ -f "$d/requirements.txt" ] && uv pip install -q --python "$py" -r "$d/requirements.txt"
  uv pip install -q --python "$py" -r requirements-dev.txt -e "libs[db]"
  # Projects with their own [project.optional-dependencies] test extras (e.g. verdict).
  if grep -q '^test = ' "$d/pyproject.toml"; then
    uv pip install -q --python "$py" -e "$d[test]"
  fi
  if [ -d "$d/src" ]; then
    (cd "$d" && MYPYPATH=src "$py" -m mypy src) || status=1
  fi
  (cd "$d" && "$py" -m pytest -q) || status=1
  echo "::endgroup::"
done
exit $status
