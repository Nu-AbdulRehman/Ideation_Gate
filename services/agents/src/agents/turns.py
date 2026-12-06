"""The three agent turns (M8 design §2). Each returns validated, code-filtered results."""

from __future__ import annotations

from typing import Any

from scoring import components as comp

from agents.kb import KB
from agents.llm import Agent, data, evidence_block, one_line
from agents.rules import (
    clean_idea,
    clean_objections,
    is_copy,
    too_big,
    valid_ids,
)


def profile_block(p: dict[str, Any]) -> str:
    skills = ", ".join(data(s) for s in p.get("skills", [])) or "none listed"
    return (f"<profile>skills: {skills}; hours per week: {p['hours_per_week']}; weeks: "
            f"{p['weeks_available']}; team size: {p['team_size']}; compute: "
            f"{data(p.get('compute'))}; goal: {data(p.get('goal'))}; interests: "
            f"{', '.join(data(i) for i in p.get('interests', [])) or 'none'}</profile>")


async def ideate(agent: Agent, kb: KB, effort: dict[str, Any], body: dict[str, Any],
                 max_ideas: int, dup_similarity: float, slack: float,
                 copy_without_customer: float = 0.92) -> dict[str, Any]:
    ev = body["evidence"]
    allowed = {e["id"] for e in ev}
    n = min(int(body.get("count") or max_ideas), max_ideas)
    parts = [profile_block(body["profile"])]
    parts += [f"<niche>{data(x)}</niche>" for x in body.get("niches", [])[:6]]
    parts += [f"<gap>{data(g['text'])}</gap>" for g in body.get("gaps", [])[:10]]
    prev = body.get("previous") or []
    parts += [f"<previous>{data(p['title'])}: {data(p['objection'])}</previous>"
              for p in prev[:6]]
    parts += [evidence_block(e) for e in ev[:30]]

    def validate(data: Any) -> list[Any]:
        ideas = data["ideas"]
        if not isinstance(ideas, list):
            raise ValueError("ideas must be a list")
        return ideas

    raw = await agent.ask(agent.system(max_ideas=n), "\n".join(parts), body.get("run_id"),
                          validate, max_tokens=2500)
    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, str]] = []
    available = comp.available_hours(body["profile"])
    for item in raw[:n * 2]:
        try:
            idea = clean_idea(item, allowed, effort)
        except ValueError as exc:
            dropped.append({"title": str(item.get("title", "?"))[:80] if isinstance(item, dict)
                            else "?", "reason": str(exc)})
            continue
        if too_big(idea["effort_hours"], available, slack):
            dropped.append({"title": idea["title"],
                            "reason": f"needs {idea['effort_hours']:.0f} h, "
                                      f"team has {available:.0f} h"})
            continue
        near = await kb.similar_products(f"{idea['title']}. {idea['one_liner']}", 3)
        copy = next((p for p in near if is_copy(
            float(p["cosine"]), idea["target_user"], p.get("customer"), dup_similarity,
            copy_without_customer)), None)
        if copy is not None:  # a renamed copy of something that exists (G§12)
            dropped.append({"title": idea["title"],
                            "reason": f"renamed copy of {copy['name']} ({copy['cosine']:.2f})"})
            continue
        kept.append(idea)
    return {"ideas": kept[:n], "dropped": dropped}


async def gaps(agent: Agent, kb: KB, body: dict[str, Any]) -> dict[str, Any]:
    ideas = body["ideas"]
    pools: dict[str, list[dict[str, Any]]] = {}
    for idea in ideas:
        pools[idea["id"]] = await kb.complaints(f"{idea['title']}. {idea['one_liner']}", 5)
    allowed = {e["id"] for pool in pools.values() for e in pool}
    parts = []
    for idea in ideas:
        parts.append(f'<idea id="{data(idea["id"])}">{data(idea["title"])}: '
                     f"{data(idea['one_liner'])}</idea>")
        parts += [evidence_block(e) for e in pools[idea["id"]]]

    def validate(data: Any) -> list[Any]:
        if not isinstance(data["ideas"], list):
            raise ValueError("ideas must be a list")
        return data["ideas"]

    raw = await agent.ask(agent.system(), "\n".join(parts), body.get("run_id"), validate)
    out: dict[str, dict[str, list[dict[str, Any]]]] = {
        i["id"]: {"added_gaps": [], "missing_features": []} for i in ideas}
    for item in raw:
        if not isinstance(item, dict) or item.get("idea_id") not in out:
            continue
        own = {e["id"] for e in pools[item["idea_id"]]} & allowed
        for field in ("added_gaps", "missing_features"):
            for g in item.get(field) or []:
                ids = valid_ids(g.get("evidence_ids") if isinstance(g, dict) else None, own)
                text = one_line(g.get("text", ""))[:300] if isinstance(g, dict) else ""
                if text and ids:
                    out[item["idea_id"]][field].append({"text": text, "evidence_ids": ids})
    return {"results": [{"idea_id": k, **v} for k, v in out.items()]}


async def skeptic(agent: Agent, kb: KB, body: dict[str, Any],
                  max_objections: int) -> dict[str, Any]:
    """Two shapes: `ideas` (Discover) or one `idea` + `dimension` (the U8 challenge)."""
    if body.get("ideas"):
        results = []
        for idea in body["ideas"]:
            found = await _attack(agent, kb, idea, body.get("evidence") or [], None,
                                  body.get("run_id"), max_objections)
            results.append({"idea_id": idea["id"], "objections": found})
        return {"results": results}
    idea = body["idea"]
    found = await _attack(agent, kb, idea, body.get("evidence") or [], body.get("dimension"),
                          body.get("run_id"), max_objections)
    return {"objections": [{"objection_id": f"obj_{n}", **o} for n, o in enumerate(found, 1)]}


async def _attack(agent: Agent, kb: KB, idea: dict[str, Any], evidence: list[dict[str, Any]],
                  dimension: str | None, run_id: str | None, limit: int) -> list[dict[str, Any]]:
    pool = list(evidence)
    title = data(idea.get("title", ""))
    summary = data(idea.get("one_liner") or idea.get("summary") or "")
    if not pool:
        pool = await kb.complaints(f"{title}. {summary}", 6)
    products = await kb.similar_products(f"{title}. {summary}", 3)
    allowed = {e["id"] for e in pool}
    parts = [f"<idea>{title}: {summary}</idea>"]
    if dimension:
        parts.append(f"Focus on the dimension: {data(dimension)}.")
    parts += [f"<product>{data(p['name'])} (similarity {float(p['cosine']):.2f})</product>"
              for p in products]
    parts += [evidence_block(e) for e in pool[:20]]

    def validate(data: Any) -> list[dict[str, Any]]:
        return clean_objections(data["objections"], allowed, limit)

    found: list[dict[str, Any]] = await agent.ask(
        agent.system(max_objections=limit), "\n".join(parts), run_id, validate)
    return [o for o in found if dimension is None or o["dimension"] == dimension]
