"""Rules enforced in code, never left to the model (M8 design §3, CLAUDE.md §1.3, §1.4)."""

from __future__ import annotations

import json
from typing import Any

from scoring import components as comp

SEVERITIES = ("low", "med", "high")
DIMENSIONS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
DEFEATING = ("demand_pain", "competition", "risk")  # a high, accepted objection here removes it


def valid_ids(ids: Any, allowed: set[str]) -> list[str]:
    if not isinstance(ids, list):
        return []
    return [i for i in dict.fromkeys(ids) if isinstance(i, str) and i in allowed]


def clean_idea(raw: Any, allowed: set[str], effort_cfg: dict[str, Any]) -> dict[str, Any]:
    """Raises ValueError with the reason when one idea can't be used (its siblings are kept)."""
    if not isinstance(raw, dict):
        raise ValueError("idea is not an object")
    title = " ".join(str(raw.get("title") or "").split())[:120]
    one_liner = " ".join(str(raw.get("one_liner") or "").split())[:300]
    user = " ".join(str(raw.get("target_user") or "").split())[:200]
    if not (title and one_liner and user):
        raise ValueError("needs a title, one_liner and target_user")
    feats = [" ".join(str(f).split())[:120] for f in raw.get("core_features") or []
             if str(f).strip()][:5]
    ids = valid_ids(raw.get("gap_evidence_ids"), allowed)
    if not ids:  # an idea that points at no real gap is dropped (D§4 M8)
        raise ValueError("no valid gap_evidence_ids")
    try:
        parts = comp.check(json.dumps({"components": raw.get("est_components") or []}), effort_cfg)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"bad est_components: {exc}") from exc
    return {"title": title, "one_liner": one_liner, "target_user": user,
            "core_features": feats,
            "why_now": " ".join(str(raw.get("why_now") or "").split())[:300],
            "gap_evidence_ids": ids, "est_components": parts,
            "effort_hours": comp.effort_hours(parts, effort_cfg)}


def words(text: str) -> set[str]:
    return {w for w in "".join(c if c.isalnum() else " " for c in text.lower()).split()
            if len(w) > 2}


def same_user(a: str, b: str | None) -> bool:
    wa, wb = words(a), words(b or "")
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.5


def is_copy(cosine: float, idea_user: str, product_customer: str | None,
            dup: float, without_customer: float) -> bool:
    """A renamed copy (G§12): very close to an existing product and aimed at the same people.
    Most product cards have no customer on record, so without one the cosine must be higher."""
    if words(product_customer or ""):
        return cosine >= dup and same_user(idea_user, product_customer)
    return cosine >= max(dup, without_customer)


def too_big(effort_hours: float, available_hours: float, slack: float) -> bool:
    """More than `slack` x the hours the team has (M8 design §3)."""
    return effort_hours > available_hours * slack


def clean_objections(raw: Any, allowed: set[str], limit: int) -> list[dict[str, Any]]:
    """Objections without a real evidence id are discarded (G§12: no evidence, no claim)."""
    if not isinstance(raw, list):
        raise ValueError("objections must be a list")
    out = []
    for o in raw:
        if not isinstance(o, dict):
            continue
        ids = valid_ids(o.get("evidence_ids"), allowed)
        dim, claim = o.get("dimension"), " ".join(str(o.get("claim") or "").split())[:300]
        sev = o.get("severity", "med")
        if dim in DIMENSIONS and claim and ids:
            out.append({"dimension": dim, "claim": claim, "evidence_ids": ids,
                        "severity": sev if sev in SEVERITIES else "med"})
    return out[:limit]


def defeated(objections: list[dict[str, Any]], accepted: set[int]) -> bool:
    """High severity on demand, competition or risk, and the critic accepted it (D§3.1)."""
    return any(o["severity"] == "high" and o["dimension"] in DEFEATING and i in accepted
               for i, o in enumerate(objections))
