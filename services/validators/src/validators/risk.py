"""Risk flags from the taxonomy (M9 design §2): legal, privacy, safety, platform_tos,
regulated_domain. A flag is raised by code from keywords in the EVIDENCE quotes, so every flag
carries the ids it came from (M11 needs at least one). A hit only in the idea's own text raises
no flag: the idea pitch is not evidence (CLAUDE.md §1.4).

M11 turns a `legal` or `safety` flag straight into a NO-GO, so those lists hold only phrases
that are about harm or the law in themselves. Everyday words ("copyright 2024", "harmless",
"address", "API") are not in them; each exclusion has a negative test."""

from __future__ import annotations

from typing import Any

from scoring.features import REGULATED, hits

LEGAL = ("illegal", "lawsuit", "sued", "violates gdpr", "gdpr fine", "gdpr violation",
         "violation of gdpr", "ccpa violation", "hipaa violation", "violates hipaa",
         "dmca takedown", "dmca notice", "without consent", "cease and desist",
         "copyright infringement", "copyright violation", "trademark infringement",
         "personal liability", "legally liable")
SAFETY = ("injur*", "unsafe for", "unsafe to use", "fatal accident", "fatal crash", "overdose",
          "self-harm", "hazardous", "life-threatening")
PRIVACY = ("privacy", "personal data", "personally identifiable", "surveill*", "biometric",
           "face recognition", "facial recognition", "fingerprint", "voice print",
           "gps tracking", "gps location", "location data", "home address", "medical record*",
           "health data", "credit card", "tracking users")
PLATFORM_TOS = ("terms of service", "violates tos", "scraping", "rate limit*", "api key",
                "banned from", "account suspended", "api access")

TAXONOMY: dict[str, tuple[str, ...]] = {
    "legal": LEGAL,
    "privacy": PRIVACY,
    "safety": SAFETY,
    "platform_tos": PLATFORM_TOS,
    "regulated_domain": REGULATED,
}


def risk_flags(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for flag, words in TAXONOMY.items():
        found: dict[str, set[str]] = {}
        for e in evidence:
            for w in hits(str(e["quote"]).lower(), words):
                found.setdefault(e["id"], set()).add(w)
        if found:
            terms = sorted({w for ws in found.values() for w in ws})[:5]
            out.append({"flag": flag, "evidence_ids": list(found)[:10],
                        "note": "evidence mentions: " + ", ".join(terms)})
    return out
