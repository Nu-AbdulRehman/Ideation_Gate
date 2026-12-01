"""Prompt and rubric registry (G§7, CLAUDE.md §1.12): versioned files with their SHA-256."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

VERSIONED = re.compile(r"^(?P<name>.+)@v(?P<version>\d+)\.[A-Za-z0-9]+$")


def list_registry(root: Path) -> list[dict[str, Any]]:
    out = []
    for kind in ("prompts", "rubrics"):
        folder = root / kind
        if not folder.is_dir():
            continue
        for f in sorted(folder.iterdir()):
            m = VERSIONED.match(f.name)
            if not f.is_file() or not m:
                continue
            out.append({
                "kind": kind, "name": m["name"], "version": int(m["version"]),
                "file": f"{kind}/{f.name}", "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
            })
    return out
