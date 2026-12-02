"""First layer against prompt injection (M5 design §4, G§5, CLAUDE.md §1.6).

Fetched text is data. HTML is reduced to text, and any sentence that reads like an
instruction aimed at a model is removed and counted. Downstream prompts still put evidence
in delimited blocks (M12); this is not the only layer.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Any

MAX_FIELD_CHARS = 10_000
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?\n])\s+")
_TAG_HINT = re.compile(r"<[a-zA-Z/!]")


class _TextOnly(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("p", "br", "li", "div", "pre", "h1", "h2", "h3", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def strip_html(text: str) -> str:
    if not _TAG_HINT.search(text):
        return html.unescape(text)
    parser = _TextOnly()
    parser.feed(text)
    parser.close()
    return "".join(parser.parts)


class Sanitiser:
    def __init__(self, patterns: list[str]) -> None:
        self.patterns = [re.compile(p, re.IGNORECASE) for p in patterns]

    def text(self, raw: str) -> tuple[str, int]:
        """Return (clean text, number of removed sentences)."""
        plain = strip_html(raw)
        kept, removed = [], 0
        for sentence in _SENTENCE_SPLIT.split(plain):
            if any(p.search(sentence) for p in self.patterns):
                removed += 1
            else:
                kept.append(sentence)
        clean = re.sub(r"[ \t\r\f\v]+", " ", " ".join(kept))
        clean = re.sub(r"\n\s*\n+", "\n", clean).strip()
        return clean[:MAX_FIELD_CHARS], removed

    def value(self, data: Any) -> tuple[Any, int]:
        """Sanitise every string inside a JSON value; keys and numbers are left alone."""
        if isinstance(data, str):
            return self.text(data)
        if isinstance(data, list):
            out, total = [], 0
            for item in data:
                clean, n = self.value(item)
                out.append(clean)
                total += n
            return out, total
        if isinstance(data, dict):
            res: dict[str, Any] = {}
            total = 0
            for k, v in data.items():
                res[k], n = self.value(v)
                total += n
            return res, total
        return data, 0
