"""Trace records as daily JSON-lines files on the trace volume (G§9 Figure 3), and drift
reports as markdown. The only place this service touches files."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any


class TraceFiles:
    def __init__(self, folder: Path, days: int) -> None:
        self.folder = folder
        self.days = days
        self._lock = asyncio.Lock()  # one writer per process; lines are appended whole

    def _path(self, day: date) -> Path:
        return self.folder / f"{day.isoformat()}.jsonl"

    async def append(self, records: list[dict[str, Any]]) -> None:
        by_day: dict[date, list[str]] = {}
        for r in records:
            day = datetime.fromisoformat(r["ts"]).astimezone(UTC).date()
            by_day.setdefault(day, []).append(json.dumps(r, sort_keys=True))
        async with self._lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            for day, lines in by_day.items():
                with self._path(day).open("a", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")

    def recent(self, today: date | None = None) -> list[dict[str, Any]]:
        """Every record of the last `days` daily files.
        ponytail: full scan of N daily files; move records to a table with an index on
        run_id if a lookup gets slow (thousands of runs)."""
        today = today or datetime.now(UTC).date()
        out: list[dict[str, Any]] = []
        for i in range(self.days - 1, -1, -1):
            path = self._path(today - timedelta(days=i))
            if not path.exists():
                continue
            with path.open(encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        out.append(json.loads(line))
                    except json.JSONDecodeError:  # a torn line must not hide the rest
                        continue
        return out

    def for_run(self, run_id: str) -> list[dict[str, Any]]:
        return [r for r in self.recent() if r.get("run_id") == run_id]


def write_report(folder: Path, name: str, text: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def latest_report(folder: Path) -> str | None:
    files = sorted(folder.glob("*.md")) if folder.exists() else []
    return files[-1].read_text(encoding="utf-8") if files else None
