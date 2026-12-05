"""Input rail (M12 design §5): length, control characters, PII redaction, injection
heuristics. The injection patterns are M5's (`config/sources.yaml`), one list for both."""

from __future__ import annotations

import re
from dataclasses import dataclass

from prometheus_client import Counter

MAX_LEN = 2000
FIELDS = {"idea", "title", "summary", "answer", "customer", "note"}  # bounded metric label
INJECTIONS = Counter("injections_blocked_total", "Injection attempts blocked", ["layer", "field"])
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PII = (
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("cnic", re.compile(r"\b\d{5}-\d{7}-\d\b")),
    ("phone", re.compile(r"(?<!\w)\+?\d[\d ()-]{8,}\d(?!\w)")),
)


@dataclass(frozen=True)
class RailResult:
    allow: bool
    redacted_text: str
    reason: str | None = None


class InputRail:
    def __init__(self, injection_patterns: list[str]) -> None:
        self.patterns = [re.compile(p, re.IGNORECASE) for p in injection_patterns]

    def check(self, text: str, field: str) -> RailResult:
        clean = _CONTROL.sub("", text)
        if len(clean) > MAX_LEN:
            return RailResult(False, "", f"too long ({len(clean)} > {MAX_LEN} characters)")
        if any(p.search(clean) for p in self.patterns):
            INJECTIONS.labels("input_rail", field if field in FIELDS else "other").inc()
            return RailResult(False, "", "text reads like an instruction to the system")
        for kind, pat in _PII:
            clean = pat.sub(f"[{kind}]", clean)
        return RailResult(True, clean.strip())
