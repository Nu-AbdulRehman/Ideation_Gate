"""The four scorers (M9 design §2-3): evidence from M6, features from code, judgment from M10.
Every score cites evidence ids from the set it was given, or abstains (CLAUDE.md §1.4)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from prometheus_client import Counter
from scoring import components as comp
from scoring import features as feats

from contracts import Dimension, DimensionScore
from validators.clients import USAGE, UpstreamError, Upstreams
from validators.risk import risk_flags

log = logging.getLogger("validators")

SCORERS: dict[str, tuple[Dimension, ...]] = {
    "demand": ("demand_pain",),
    "compdiff": ("competition", "differentiation"),
    "feasibility": ("feasibility", "learning"),
    "risk": ("risk",),
}
SCORES = Counter("validator_scores_total", "Scores returned", ["dimension", "outcome"])
UPSTREAM_ERRORS = Counter("validator_upstream_errors_total", "Upstream failures", ["upstream"])


def abstain(dimension: Dimension, rubric: str, reason: str) -> DimensionScore:
    SCORES.labels(dimension, "abstained").inc()
    return DimensionScore(dimension=dimension, score=None, confidence=0.0, evidence_ids=[],
                          reason=reason, rubric_version=rubric, model="none")


def _words(text: str) -> set[str]:
    return {w for w in "".join(c if c.isalnum() else " " for c in text.lower()).split()
            if len(w) > 2}


def same_customer(idea_customer: str, product_customer: str | None) -> bool:
    """Code decides, not a model: the two customer descriptions share at least half of the
    shorter one's words. Unknown on either side counts as not the same customer."""
    a, b = _words(idea_customer), _words(product_customer or "")
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.5


class Validators:
    def __init__(self, up: Upstreams, effort_cfg: dict[str, Any], components_prompt: dict[str, Any],
                 rubric_version: int, search_k: int, agent_model: str,
                 duplicate_cosine: float, deadline_s: float = 120.0) -> None:
        self.up = up
        self.effort = effort_cfg
        self.prompt = components_prompt
        self.rv = rubric_version
        self.k = search_k
        self.agent_model = agent_model
        self.duplicate_cosine = duplicate_cosine
        self.deadline_s = deadline_s

    def rubric(self, dimension: str) -> str:
        return f"{dimension}@v{self.rv}"

    # ---- shared steps ----

    async def _evidence(self, queries: list[tuple[str, list[str] | None, int]],
                        run_id: str | None) -> list[dict[str, Any]]:
        """Run the searches, keep the first occurrence of each id."""
        results = await asyncio.gather(*(self.up.search(q, k, kind, run_id)
                                         for q, kind, k in queries))
        seen: dict[str, dict[str, Any]] = {}
        for items in results:
            for e in items:
                seen.setdefault(e["id"], e)
        return list(seen.values())

    async def _flagged(self, text: str, kind: list[str] | None,
                       run_id: str | None) -> list[dict[str, Any]]:
        """k results (optionally one kind) plus 4 complaint cards, each marked `is_complaint`
        so the complaint_count / gap_mentions features are real counts."""
        main, complaint = await asyncio.gather(
            self.up.search(text, self.k, kind, run_id),
            self.up.search(text, 4, ["complaint"], run_id))
        flagged = {e["id"] for e in complaint}
        return list({e["id"]: {**e, "is_complaint": e["id"] in flagged}
                     for e in [*main, *complaint]}.values())

    async def _score(self, dimension: Dimension, idea: dict[str, str], features: dict[str, Any],
                     evidence: list[dict[str, Any]], run_id: str | None,
                     step_id: int | None) -> DimensionScore:
        rubric = self.rubric(dimension)
        if not evidence:
            return abstain(dimension, rubric, "no evidence")
        payload = {
            "dimension": dimension, "rubric_version": rubric, "idea": idea,
            "features": features,
            "evidence": [{k: e[k] for k in ("id", "source", "quote")} for e in evidence],
            "run_id": run_id, "step_id": step_id,
        }
        try:
            s = await self.up.score(payload)
        except UpstreamError as exc:
            UPSTREAM_ERRORS.labels(exc.name).inc()
            return abstain(dimension, rubric, "scorer unavailable")
        # The model may only cite what it was given; M10 filters too, this is the second lock.
        allowed = {e["id"] for e in evidence}
        ids = [i for i in s.evidence_ids if i in allowed]
        if s.score is not None and not ids:
            return abstain(dimension, rubric, "no valid evidence ids")
        SCORES.labels(dimension, "scored" if s.score is not None else "abstained").inc()
        return s.model_copy(update={"evidence_ids": ids, "features": features,
                                    "rubric_version": rubric})

    async def _analyst(self, idea_text: str, evidence: list[dict[str, Any]]) -> dict[str, Any]:
        try:
            return await self.up.features(idea_text, [e["id"] for e in evidence])
        except UpstreamError as exc:  # M7 down: its numbers stay None, the score still runs
            UPSTREAM_ERRORS.labels(exc.name).inc()
            return {}

    # ---- the four scorers ----

    async def run(self, scorer: str, req: dict[str, Any]) -> dict[str, Any]:
        fn = {"demand": self.demand, "compdiff": self.compdiff,
              "feasibility": self.feasibility, "risk": self.risk}[scorer]
        usage = {"tokens": 0.0, "usd": 0.0}
        USAGE.set(usage)  # shared by the tasks this request starts
        try:
            async with asyncio.timeout(self.deadline_s):  # the whole request, not each call
                out: dict[str, Any] = await fn(req)
        except TimeoutError:
            # A timeout ends in abstentions that say why, never in a 5xx (CLAUDE.md §1.9).
            UPSTREAM_ERRORS.labels("deadline").inc()
            log.warning("scorer %s passed its %.0fs deadline", scorer, self.deadline_s)
            why = f"deadline of {self.deadline_s:.0f} s passed"
            out = {"scores": [abstain(d, self.rubric(d), why) for d in SCORERS[scorer]],
                   "extras": {"deadline_passed": True}, "evidence_ids": []}
        out["usage"] = usage
        return out

    async def demand(self, req: dict[str, Any]) -> dict[str, Any]:
        idea, run_id, step = req["idea"], req.get("run_id"), req.get("step_id")
        text = f"{idea['title']}. {idea['summary']}"
        evidence = await self._flagged(text, None, run_id)
        analyst = await self._analyst(text, evidence)
        f = feats.compute("demand_pain", idea, evidence, analyst, req["profile"])
        s = await self._score("demand_pain", idea, f, evidence, run_id, step)
        return {"scores": [s], "extras": {}, "evidence_ids": [e["id"] for e in evidence]}

    async def compdiff(self, req: dict[str, Any]) -> dict[str, Any]:
        idea, run_id, step = req["idea"], req.get("run_id"), req.get("step_id")
        text = f"{idea['title']}. {idea['summary']}"
        evidence = await self._flagged(text, ["product"], run_id)
        analyst = await self._analyst(text, evidence)
        scores = await asyncio.gather(*(
            self._score(d, idea, feats.compute(d, idea, evidence, analyst, req["profile"]),
                        evidence, run_id, step) for d in ("competition", "differentiation")))
        near = analyst.get("nearest_product") or {}  # shape checked in the client
        dup = None
        if near and near["cosine"] >= self.duplicate_cosine:
            dup = {"product_name": near["name"], "card_id": near["card_id"],
                   "similarity": near["cosine"],
                   "same_customer": same_customer(req.get("customer", ""), near.get("customer"))}
        return {"scores": list(scores), "extras": {"duplicate_candidate": dup},
                "evidence_ids": [e["id"] for e in evidence]}

    async def _components(self, idea: dict[str, str], evidence: list[dict[str, Any]],
                          run_id: str | None, step: int | None) -> list[dict[str, str]] | None:
        """The plan's components (decision 0008): the shared step, with its real schema."""

        async def chat(msgs: list[dict[str, str]], fmt: dict[str, Any]) -> str:
            return await self.up.llm(msgs, self.agent_model, run_id, step, fmt)

        try:
            plan: list[dict[str, str]] = list(
                await comp.alist_components(idea, evidence, chat, self.prompt, self.effort))
            return plan
        except UpstreamError as exc:
            UPSTREAM_ERRORS.labels(exc.name).inc()
            return None
        except (ValueError, TypeError):  # two unusable answers: no plan, no invented hours
            return None

    async def feasibility(self, req: dict[str, Any]) -> dict[str, Any]:
        idea, profile = req["idea"], req["profile"]
        run_id, step = req.get("run_id"), req.get("step_id")
        text = f"{idea['title']}. {idea['summary']}"
        evidence = await self._evidence(
            [(f"{text} how hard to build technical challenges", None, self.k)], run_id)
        plan = await self._components(idea, evidence, run_id, step)
        learning = asyncio.create_task(self._score(
            "learning", idea, feats.compute("learning", idea, evidence, {}, profile),
            evidence, run_id, step))
        extras: dict[str, Any] = {"components": plan, "components_failed": plan is None}
        if plan is None:  # no plan means no hours: abstain rather than invent a number
            feas = abstain("feasibility", self.rubric("feasibility"), "no component plan")
            extras.update(effort_hours=None, available_hours=comp.available_hours(profile))
        else:
            f = feats.compute("feasibility", idea, evidence, {}, profile, plan, self.effort)
            feas = await self._score("feasibility", idea, f, evidence, run_id, step)
            extras.update(effort_hours=f["effort_hours"], available_hours=f["available_hours"],
                          hours_margin=f["hours_margin"], skills_to_learn=f["skills_to_learn"])
        return {"scores": [feas, await learning], "extras": extras,
                "evidence_ids": [e["id"] for e in evidence]}

    async def risk(self, req: dict[str, Any]) -> dict[str, Any]:
        idea, run_id, step = req["idea"], req.get("run_id"), req.get("step_id")
        text = f"{idea['title']}. {idea['summary']}"
        evidence = await self._evidence(
            [(text, None, self.k)], run_id)
        f = feats.compute("risk", idea, evidence, {}, req["profile"])
        s = await self._score("risk", idea, f, evidence, run_id, step)
        return {"scores": [s], "extras": {"risk_flags": risk_flags(evidence)},
                "evidence_ids": [e["id"] for e in evidence]}
