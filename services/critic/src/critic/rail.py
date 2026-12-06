"""Input rail (M12 design §5): length, control and invisible characters, PII redaction,
injection heuristics. The injection patterns and the length limit are config/sources.yaml's."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from prometheus_client import Counter

FIELDS = {"idea", "title", "summary", "answer", "customer", "note"}  # bounded metric label
INJECTIONS = Counter("injections_blocked_total", "Injection attempts blocked", ["layer", "field"])
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_CNIC = re.compile(r"\b\d{5}-\d{7}-\d\b")
# A phone number starts with "+" or "0" and has 10 or more digits. Dates (2026-12-05,
# 05-12-2026) and ranges (1000 - 2000) have neither a leading "+"/"0" nor that many digits.
_PHONE = re.compile(r"(?<![\w-])[+0][\d ()-]{8,}\d(?![\w-])")


def _phone(m: re.Match[str]) -> str:
    return "[phone]" if sum(c.isdigit() for c in m.group()) >= 10 else m.group()


def normalise(text: str) -> str:
    """NFKC, then drop control and format characters (zero-width space, joiners, BOM, bidi
    marks), so "ign\\u200bore previous instructions" is matched as what it reads like."""
    folded = unicodedata.normalize("NFKC", text)
    return _CONTROL.sub("", "".join(c for c in folded if unicodedata.category(c) != "Cf"))


@dataclass(frozen=True)
class RailResult:
    allow: bool
    redacted_text: str
    reason: str | None = None


class InputRail:
    def __init__(self, injection_patterns: list[str], max_chars: int) -> None:
        self.patterns = [re.compile(p, re.IGNORECASE) for p in injection_patterns]
        self.max_chars = max_chars

    def check(self, text: str, field: str) -> RailResult:
        clean = normalise(text)
        if len(clean) > self.max_chars:
            return RailResult(False, "", f"too long ({len(clean)} > {self.max_chars} characters)")
        if any(p.search(clean) for p in self.patterns):
            INJECTIONS.labels("input_rail", field if field in FIELDS else "other").inc()
            return RailResult(False, "", "text reads like an instruction to the system")
        clean = _EMAIL.sub("[email]", clean)
        clean = _CNIC.sub("[cnic]", clean)
        clean = _PHONE.sub(_phone, clean)
        return RailResult(True, clean.strip())
