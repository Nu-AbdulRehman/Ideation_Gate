from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from scouts.clients.tools import ToolsClient

Kind = Literal["launch", "product", "pain", "feature_request"]


@dataclass(frozen=True)
class RawItem:
    source: str
    external_id: str
    kind: Kind
    url: str
    payload: dict[str, Any]


@dataclass
class ScanResult:
    """What one page of a scan produced, plus the cursor to save once the run succeeds."""

    items: list[RawItem]
    cursor: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ScanArgs:
    max_pages: int
    cursor: dict[str, Any]
    query: str | None = None
    since_ts: int | None = None  # unix seconds; only items created after this
    per_month_pages: int | None = None  # backfill: this many pages per calendar month


class Scanner(Protocol):
    def __call__(self, tools: ToolsClient, args: ScanArgs,
                 cfg: dict[str, Any]) -> AsyncIterator[ScanResult]: ...


def clip(text: Any, n: int = 3000) -> str:
    return str(text or "")[:n]
