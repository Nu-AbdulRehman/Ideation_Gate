"""Code-computed features per dimension (D§4 M9, CLAUDE.md §1.3: numbers come from code).

The scorer sees these in the FEATURES line of its prompt. Training rows and the M9 scorers
must compute them the same way, so this is the one place they are defined.
Shared by the M10t dataset builder and the M9 validators (they import it from here).

Inputs are plain dicts so this has no dependency on the kb or the analyst service:
- idea: {"title", "summary"}
- evidence: [{"id", "source", "quote", "is_complaint"}]
- analyst: the M7 POST /features response, or {} when M7 is unavailable
- profile: {"skills", "hours_per_week", "weeks_available", "team_size", "compute", "goal",
  "interests"}
- components: the plan's [{"name", "size"}] for feasibility (components.py)
"""

from __future__ import annotations

import re
from typing import Any

from scoring import components as comp

# Small, explicit vocabularies: a keyword hit is a signal for the model, never a verdict.
# A word matches whole (plus a plural s/es): "go" never matches "google", "tax" never
# "taxonomy". A trailing * marks a deliberate stem: "diagnos*" matches diagnosis, diagnose.
# Stems stay narrow ("investment*", not "invest*", which hits "investigate"); the Go language
# is matched only as "golang" or "go lang", since "go" is also an English verb.
SKILLS = (
    "python",
    "javascript",
    "typescript",
    "react",
    "node",
    "django",
    "flask",
    "fastapi",
    "sql",
    "postgres",
    "docker",
    "kubernetes",
    "machine learning",
    "deep learning",
    "nlp",
    "computer vision",
    "llm",
    "data analysis",
    "mobile",
    "android",
    "ios",
    "flutter",
    "web scraping",
    "payments",
    "search",
    "streaming",
    "real-time",
    "embedded",
    "iot",
    "blockchain",
    "security",
    "cloud",
    "aws",
    "devops",
    "ci/cd",
    "graphql",
    "rust",
    "golang",
    "go lang",
    "java",
    "c++",
    "unity",
    "game",
    "browser extension",
    "chrome extension",
    "api",
)
REGULATED = (
    "medical",
    "health",
    "healthcare",
    "patient",
    "diagnos*",
    "clinic",
    "clinical",
    "therap*",
    "prescription",
    "bank",
    "banking",
    "loan",
    "credit",
    "investment*",
    "investor*",
    "investing",
    "trading",
    "insurance",
    "tax",
    "legal advice",
    "lawyer",
    "children",
    "kid",
    "minor",
    "gambling",
    "betting",
    "crypto",
    "cryptocurrenc*",
    "weapon",
    "drug",
    "surveillance",
    "biometric",
    "facial recognition",
)
PLATFORMS = (
    "api",
    "instagram",
    "tiktok",
    "twitter",
    "x.com",
    "facebook",
    "whatsapp",
    "linkedin",
    "youtube",
    "reddit",
    "discord",
    "slack",
    "shopify",
    "app store",
    "play store",
    "openai",
    "chatgpt",
    "scrape",
    "scraper",
    "scraping",
)
PERSONAL_DATA = {
    "location": ("location", "gps", "address"),
    "health": ("health", "medical", "symptom", "mental"),
    "financial": ("bank", "salary", "income", "payment", "credit card"),
    # Not a bare "face": "users face this problem" is not biometric data.
    "biometric": (
        "face recognition",
        "face id",
        "facial",
        "fingerprint",
        "biometric",
        "voice print",
    ),
    "contacts": ("contacts", "phone number", "email list"),
    "camera": ("camera", "webcam", "photo of"),
    "children": ("child", "children", "kid", "student records"),
}


def _text(idea: dict[str, Any], evidence: list[dict[str, Any]]) -> str:
    parts = [idea.get("title", ""), idea.get("summary", "")]
    parts += [e.get("quote", "") for e in evidence]
    return " ".join(str(p) for p in parts).lower()


def _pattern(word: str) -> re.Pattern[str]:
    # Lookarounds, not \b: "c++" and "ci/cd" end in non-word characters, where \b fails.
    if word.endswith("*"):
        return re.compile(rf"(?<![a-z0-9]){re.escape(word[:-1])}")
    return re.compile(rf"(?<![a-z0-9]){re.escape(word)}(?:s|es)?(?![a-z0-9])")


_PATTERNS: dict[str, re.Pattern[str]] = {}


def _hits(text: str, words: tuple[str, ...]) -> list[str]:
    out = []
    for w in words:
        pat = _PATTERNS.get(w) or _PATTERNS.setdefault(w, _pattern(w))
        if pat.search(text):
            out.append(w.rstrip("*"))
    return out


def evidence_counts(evidence: list[dict[str, Any]]) -> dict[str, int]:
    """Independent sources = distinct cards (the part of the id before '#')."""
    cards = {str(e["id"]).split("#", 1)[0] for e in evidence}
    return {
        "n_sources": len(cards),
        "n_platforms": len({e["source"] for e in evidence}),
        "complaint_count": sum(1 for e in evidence if e.get("is_complaint")),
    }


def skills(idea: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    # The idea alone says what must be built; evidence quotes talk about other products.
    needed = _hits(_text(idea, []), SKILLS)
    have = {s.lower() for s in profile.get("skills", [])}
    to_learn = [s for s in needed if s not in have]
    overlap = 1.0 if not needed else round(1 - len(to_learn) / len(needed), 2)
    return {"skills_needed": needed, "skills_to_learn": to_learn, "skill_overlap": overlap}


def compute(
    dimension: str,
    idea: dict[str, Any],
    evidence: list[dict[str, Any]],
    analyst: dict[str, Any],
    profile: dict[str, Any],
    components: list[dict[str, str]] | None = None,
    effort_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The FEATURES dict for one (idea, dimension). Missing analyst values stay None.
    Feasibility also needs the plan's `components` (the component step, decision 0008)."""
    counts = evidence_counts(evidence)
    nearest = (analyst.get("nearest_product") or {}).get("name")
    competition = {
        "n_competitors": analyst.get("n_competitors"),
        "max_similarity": analyst.get("max_similarity"),
        "nearest_product": nearest,
    }
    if dimension == "demand_pain":
        return {**counts, "trend_growth": analyst.get("trend_growth")}
    if dimension == "competition":
        return {**competition, "niche_saturation": analyst.get("niche_label") == "saturated"}
    if dimension == "differentiation":
        return {**competition, "gap_mentions": counts["complaint_count"]}
    sk = skills(idea, profile)
    if dimension == "feasibility":
        if components is None:
            raise ValueError("feasibility features need the component list (decision 0008)")
        effort = comp.effort_hours(components, effort_cfg or comp.load_effort())
        avail = comp.available_hours(profile)
        return {
            "components": comp.as_strings(components),
            "effort_hours": effort,
            "available_hours": avail,
            "hours_margin": comp.hours_margin(effort, avail),
            "skills_needed": sk["skills_needed"],
            "skills_to_learn": sk["skills_to_learn"],
            "skill_overlap": sk["skill_overlap"],
            "profile_compute": profile.get("compute"),
        }
    if dimension == "risk":
        text = _text(idea, evidence)
        kinds = [k for k, words in PERSONAL_DATA.items() if _hits(text, words)]
        return {
            "regulated_keyword_hits": _hits(text, REGULATED),
            "platform_dependency_count": len(_hits(text, PLATFORMS)),
            "personal_data_kinds": kinds,
        }
    if dimension == "learning":
        return {
            "skills_to_learn": sk["skills_to_learn"],
            "skill_overlap": sk["skill_overlap"],
            "profile_interests": list(profile.get("interests", [])),
            "profile_goal": profile.get("goal"),
        }
    raise ValueError(f"unknown dimension {dimension!r}")
hits = _hits  # public name for the M9 risk flags
