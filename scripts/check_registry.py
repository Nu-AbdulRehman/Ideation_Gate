#!/usr/bin/env python3
"""Fail if a versioned prompt or rubric file changed in place (CLAUDE.md §1.12, G§7).

Every file under prompts/ and rubrics/ named `<name>@v<N>.<ext>` that already exists on the
base branch must be byte-identical there. A change means a new `@v<N+1>` file.
Usage: scripts/check_registry.py [base-branch]   (default: $GITHUB_BASE_REF, else dev)
Stdlib only.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

VERSIONED = re.compile(r"^.+@v\d+\.[A-Za-z0-9]+$")


def base_content(ref: str, path: str) -> bytes | None:
    res = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, check=False)
    return res.stdout if res.returncode == 0 else None


def changed_in_place(root: Path, ref: str) -> list[str]:
    bad = []
    for kind in ("prompts", "rubrics"):
        folder = root / kind
        if not folder.is_dir():
            continue
        for f in sorted(folder.iterdir()):
            if not f.is_file() or not VERSIONED.match(f.name):
                continue
            rel = f"{kind}/{f.name}"
            old = base_content(ref, rel)
            # Compare as git stores text: a CRLF checkout on Windows is not an edit.
            new = f.read_bytes().replace(b"\r\n", b"\n")
            if old is not None and old.replace(b"\r\n", b"\n") != new:
                bad.append(rel)
    return bad


def main(argv: list[str]) -> int:
    base = argv[1] if len(argv) > 1 else os.environ.get("GITHUB_BASE_REF") or "dev"
    ref = f"origin/{base}"
    root = Path(__file__).resolve().parent.parent
    known = subprocess.run(["git", "rev-parse", "--verify", "--quiet", ref],
                           capture_output=True, check=False)
    if known.returncode != 0:  # without the base every file looks new: never pass blind
        print(f"base {ref} not found; run `git fetch origin {base}` first")
        return 2
    bad = changed_in_place(root, ref)
    if bad:
        print("Versioned files edited in place; add a new @vN+1 file instead:")
        for b in bad:
            print(f"  {b}")
        return 1
    print(f"registry check: ok (against {ref})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
