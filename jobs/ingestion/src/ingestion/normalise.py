"""Raw scout items → IdeaCard fields (M6i design §2). Pure functions, no I/O.

Problem and customer come from heuristics; the LLM extraction step is on the cut list
(03-SCHEDULE) and is not used, so a card without a clear problem keeps the summary."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from contracts import IdeaCard

TRACKING = re.compile(r"^(utm_.*|ref|ref_src|source|fbclid|gclid|mc_cid|mc_eid)$", re.I)
SHOW_HN = re.compile(r"^\s*show\s+hn\s*[:\-–—]\s*", re.I)
ASK_HN = re.compile(r"^\s*ask\s+hn\s*[:\-–—]\s*", re.I)
NAME_SPLIT = re.compile(r"\s+[–—\-:|]\s+")
FOR_WHOM = re.compile(
    r"\bfor\s+((?:[a-z0-9+#.\-]+\s+){0,3}?(?:developers|devs|engineers|teams|students|teachers|"
    r"founders|startups|creators|designers|marketers|businesses|companies|freelancers|"
    r"writers|researchers|parents|kids|people|users|makers|gamers|musicians|doctors|"
    r"nurses|clinicians|patients|lawyers|accountants|investors|traders|beginners|"
    r"agencies|shops|stores|smbs|smes|enterprises|admins|sysadmins|operators))\b",
    re.I,
)


def canonical_url(url: str) -> str:
    """Lowercase scheme/host, drop www., tracking params, fragment and trailing slash."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    if parts.port and parts.port not in (80, 443):
        host = f"{host}:{parts.port}"
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not TRACKING.match(k)))
    path = parts.path.rstrip("/")
    return urlunsplit(((parts.scheme or "https").lower(), host, path, query, ""))


def card_id(url: str) -> str:
    # 12 hex digits: ~1 % collision odds only past ~2.4 million cards (birthday bound).
    return "card_" + hashlib.sha1(canonical_url(url).encode()).hexdigest()[:12]


def _date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _first_paragraph(text: str, limit: int = 600) -> str:
    para = next((p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()), "")
    return para[:limit]


def _customer(*texts: str) -> str:
    for t in texts:
        m = FOR_WHOM.search(t or "")
        if m:
            return m.group(1).strip().lower()
    return ""


def _split_name(title: str) -> tuple[str, str]:
    parts = NAME_SPLIT.split(title, maxsplit=1)
    name = parts[0].strip()
    return (name, parts[1].strip()) if len(parts) == 2 else (name, "")


def normalise(source: str, kind: str, url: str, payload: dict[str, Any],
              fetched_at: datetime) -> dict[str, Any] | None:
    """Return the card fields for one raw item, or None if it can't make a useful card."""
    p = payload
    card: dict[str, Any]
    if source == "hackernews" and kind == "launch":
        name, tagline = _split_name(SHOW_HN.sub("", p.get("title") or ""))
        text = p.get("story_text") or ""
        card = dict(name=name, summary=tagline or _first_paragraph(text, 200), text=text,
                    stage="launched", is_product=True, url=p.get("url") or url,
                    alt_url=p.get("hn_url"))
    elif source == "hackernews":
        question = ASK_HN.sub("", p.get("title") or "")
        text = p.get("story_text") or ""
        card = dict(name=question, summary=question, text=text,
                    problem=(question + ". " + _first_paragraph(text)).strip(". "),
                    is_complaint=True, url=p.get("hn_url") or url)
    elif source == "github" and kind == "product":
        full = p.get("full_name") or ""
        desc = p.get("description") or ""
        topics = list(p.get("topics") or [])
        card = dict(name=full.split("/")[-1] or full, summary=desc,
                    text=f"{full}. {desc} Topics: {', '.join(topics)}.", niche_tags=topics,
                    stage="open-source", is_product=True, url=url,
                    alt_url=p.get("homepage") or None)
    elif source == "github":
        title = p.get("title") or ""
        body = p.get("body") or ""
        repo = p.get("repo") or ""
        card = dict(name=title, summary=f"Feature request on {repo}: {title}", text=body,
                    problem=(title + ". " + _first_paragraph(body)).strip(". "),
                    customer=f"users of {repo}" if repo else "", is_complaint=True, url=url)
    elif source == "producthunt":
        topics = list(p.get("topics") or [])
        card = dict(name=p.get("name") or "", summary=p.get("tagline") or "",
                    text=p.get("description") or "", niche_tags=topics, stage="launched",
                    is_product=True, url=p.get("website") or url, alt_url=url)
    else:
        return None

    if not (card.get("name") or "").strip():
        return None
    card.setdefault("problem", "")
    if card.get("is_product") and not card["problem"]:
        card["problem"] = card.get("summary", "")
    if not card.get("customer"):
        card["customer"] = _customer(card.get("summary", ""), card.get("text", ""))
    card.update(
        id=card_id(card["url"]), source=source, published_at=_date(p.get("created_at")),
        fetched_at=fetched_at.astimezone(UTC), name=card["name"][:300],
        summary=(card.get("summary") or "")[:1000], problem=card["problem"][:2000],
        text=(card.get("text") or "")[:20000],
    )
    fields = {k: v for k, v in card.items() if k != "alt_url"}
    IdeaCard.model_validate(fields)  # every card matches the G§2.1 contract
    return card
