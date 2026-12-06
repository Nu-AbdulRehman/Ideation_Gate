"""Validate (D§3.2), Challenge (U8) and What-if (U7) as explicit state machines.

States are the names passed to `Runner.step`; the order is fixed in code, and every number that
reaches the verdict comes from code or the services, never from this file's prompts (§1.3).
INTAKE -> CLARIFY? -> WAIT_ANSWER -> EVIDENCE -> WAIT_APPROVAL? -> SCORING -> FEATURES ->
VERDICT -> CARD -> DONE; any state may end in FAILED or STOPPED_BUDGET."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any

import yaml

from contracts import DIMENSIONS
from orchestrator.clients import UpstreamError, Upstreams
from orchestrator.runner import Ctx, Runner, RunStopped
from orchestrator.store import Store

log = logging.getLogger("orchestrator")
SCORERS = ("demand", "compdiff", "feasibility", "risk")
SCORER_DIMS = {"demand": ("demand_pain",), "compdiff": ("competition", "differentiation"),
               "feasibility": ("feasibility", "learning"), "risk": ("risk",)}
DEFEATING = ("demand_pain", "competition", "risk")  # M8 design §3


def one_line(text: str) -> str:
    return " ".join(str(text).split())


def abstained(dimension: str, rubric_set: str, reason: str) -> dict[str, Any]:
    return {"dimension": dimension, "score": None, "confidence": 0.0, "evidence_ids": [],
            "features": {}, "reason": reason, "rubric_version": f"{dimension}@{rubric_set}",
            "model": "none"}


def parse_intake(raw: str) -> dict[str, str]:
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("not an object")
    return {"problem": one_line(data.get("problem") or "")[:500],
            "customer": one_line(data.get("customer") or "")[:300]}


def questions_for(intake: dict[str, str], limit: int) -> list[dict[str, str]]:
    """Code decides what to ask: only fields that feed a gate or a feature (U5), at most 2.
    Customer feeds the duplicate gate; the problem feeds evidence search and demand."""
    out = []
    if not intake["customer"]:
        out.append({"field": "customer", "text": "Who is this for? A few words are enough."})
    if not intake["problem"]:
        out.append({"field": "problem", "text": "What problem does it solve for them?"})
    return out[:limit]


class Workflows:
    def __init__(self, runner: Runner, store: Store, up: Upstreams, intake_prompt: dict[str, Any],
                 evidence_gate: dict[str, int], rubric_set: str,
                 scout_pages: int = 6, max_questions: int = 2) -> None:
        self.r, self.store, self.up = runner, store, up
        self.scout_pages, self.max_questions = scout_pages, max_questions
        self.prompt = intake_prompt
        self.gate = evidence_gate
        self.rubric_set = rubric_set

    # ================= Validate =================

    async def validate(self, ctx: Ctx, body: dict[str, Any]) -> dict[str, Any]:
        idea_id, version = body["idea_id"], int(body["version"])
        text, profile = body["idea_text"], body["profile"]

        prior = await self._prior(idea_id, version, text)
        if prior is not None:  # re-run only what changed (D§4 M3, decision 0012)
            return await self._rerun(ctx, body, prior)

        intake = {"problem": "", "customer": ""}
        async with self.r.step(ctx, "INTAKE", "intake"):
            # A generated idea already states its user and problem: nobody to ask (Discover).
            intake = body.get("intake") or await self._intake(ctx, text)

        answers: dict[str, str] = {}
        qs = questions_for(intake, self.max_questions)
        if qs:
            async with self.r.step(ctx, "CLARIFY", "intake"):
                pass
            for n, q in enumerate(qs, 1):
                pending = {"id": f"{ctx.run_id}-q{n}", "text": q["text"], "field": q["field"]}
                answers[q["field"]] = one_line(await self.r.wait_for(
                    ctx, "WAIT_ANSWER", "pending_question", pending, "question"))[:500]
        customer = answers.get("customer") or intake["customer"]
        problem = answers.get("problem") or intake["problem"]
        title = one_line(text.strip().splitlines()[0])[:300] or "idea"
        idea = {"title": title, "summary": one_line(problem or text)[:1000]}

        async with self.r.step(ctx, "EVIDENCE", "kb"):
            evidence = await self._evidence(ctx, idea, problem,
                                            interactive=body.get("interactive", True))

        async with self.r.step(ctx, "SCORING", "validators"):
            scores, extras, evidence_ids = await self._score_all(ctx, idea, profile, customer)
        return await self._finish(ctx, body, idea, customer, evidence, scores, extras,
                                  evidence_ids)

    async def _prior(self, idea_id: str, version: int, text: str) -> dict[str, Any] | None:
        """The previous version's saved run, when it can be built on: the idea text is
        unchanged and the run saved what a re-run needs. Anything else scores from scratch."""
        if version < 2:
            return None
        old_text = await self.store.idea_text(idea_id, version - 1)
        old = await self.store.structured(idea_id, version - 1)
        if old_text is None or old is None or one_line(old_text) != one_line(text):
            return None
        needed = ("verdict_input", "profile", "customer", "idea", "extras", "evidence",
                  "rubric_set", "flags")
        if not all(k in old for k in needed):
            return None
        # A run degraded by an outage or a bad answer is never built on (CLAUDE.md §1.11), and
        # scores made under another rubric set are not reused under this one (§1.12).
        if old["flags"] or old["rubric_set"] != self.rubric_set:
            return None
        return old

    async def _rerun(self, ctx: Ctx, body: dict[str, Any], old: dict[str, Any]
                     ) -> dict[str, Any]:
        """Same idea text. Evidence, intake and the idea-only scores come from the previous
        version; only what depends on the profile is scored again (feasibility and learning),
        and only if the profile changed. M11 then decides again."""
        profile = body["profile"]
        async with self.r.step(ctx, "REUSE", "m3"):
            scores = {s["dimension"]: s for s in old["verdict_input"]["scores"]}
            extras = dict(old["extras"])
            evidence_ids = list(dict.fromkeys(
                i for s in scores.values() for i in s["evidence_ids"]))
            changed = old["profile"] != profile
        if changed:
            async with self.r.step(ctx, "SCORING", "validators"):
                fresh, more, ids = await self._score_all(
                    ctx, old["idea"], profile, old["customer"], names=("feasibility",),
                    base=scores)
                scores, extras = fresh, {**extras, **more}
                evidence_ids = list(dict.fromkeys([*evidence_ids, *ids]))
        return await self._finish(ctx, body, old["idea"], old["customer"], old["evidence"],
                                  scores, extras, evidence_ids)

    async def _finish(self, ctx: Ctx, body: dict[str, Any], idea: dict[str, str], customer: str,
                      evidence: list[dict[str, Any]], scores: dict[str, dict[str, Any]],
                      extras: dict[str, Any], evidence_ids: list[str]) -> dict[str, Any]:
        run_id, idea_id, version = ctx.run_id, body["idea_id"], int(body["version"])
        profile = body["profile"]
        async with self.r.step(ctx, "FEATURES", "m3"):
            cited = list(dict.fromkeys(
                [*evidence_ids, *(i for s in scores.values() for i in s["evidence_ids"])]))
            items = await self.up.evidence(cited)
            features = self._features(items, extras)

        async with self.r.step(ctx, "VERDICT", "verdict"):
            verdict_input = {
                "idea_id": idea_id, "version": version, "run_id": run_id,
                "profile": {k: profile[k] for k in
                            ("goal", "hours_per_week", "weeks_available", "team_size")},
                "scores": [scores[d] for d in DIMENSIONS], "features": features,
                "rubrics_version": self.rubric_set,
            }
            verdict = await self.up.verdict(verdict_input, run_id)

        async with self.r.step(ctx, "CARD", "m3"):
            # `profile` and `customer` are kept so the next version can build on this one.
            carry = {"profile": profile, "customer": customer, "rubric_set": self.rubric_set,
                     "flags": sorted(ctx.flags), **(body.get("carry") or {})}
            result = await self._card(idea_id, version, run_id, verdict, verdict_input, items,
                                      extras, idea, evidence, carry)
            # The gateway's cache never stores a result degraded by an outage or a bad answer.
            result.update({f: True for f in sorted(ctx.flags)})
            return result

    async def _intake(self, ctx: Ctx, text: str) -> dict[str, str]:
        msgs = [{"role": "system", "content": self.prompt["system"]},
                {"role": "user", "content": f"IDEA:\n{text[:2000]}"}]
        for _attempt in range(2):
            try:
                resp = await self.up.llm(msgs, ctx.run_id, ctx.step_id)
            except UpstreamError:
                break  # M5/Groq down: ask the user instead of guessing
            await self.r.charge(ctx, tokens=resp.get("tokens_in", 0) + resp.get("tokens_out", 0),
                                usd=float(resp.get("cost_usd", 0)))
            try:
                return parse_intake(resp["content"])
            except (ValueError, KeyError) as exc:
                msgs = [*msgs, {"role": "assistant", "content": str(resp.get("content"))[:1000]},
                        {"role": "user",
                         "content": self.prompt["retry_note"].format(error=exc)}]
        return {"problem": "", "customer": ""}

    async def _evidence(self, ctx: Ctx, idea: dict[str, str], problem: str,
                        interactive: bool = True) -> list[dict[str, Any]]:
        query = f"{idea['title']}. {problem or idea['summary']}"
        items = await self.up.search(query, 30, ctx.run_id)
        if self._enough(items):
            return items
        # Below the evidence gate: a deeper search costs pages, so M12 decides (U4).
        estimate = {"pages": self.scout_pages, "tokens": 0, "usd": 0.0}
        gate = await self.up.budget_gate(ctx.run_id, "deep_search", estimate, ctx.spent)
        go = gate["decision"] == "ok"
        if gate["decision"] == "needs_approval" and not interactive:
            go = False  # a Discover survivor has no user to ask: continue with what exists
        elif gate["decision"] == "needs_approval":
            pending = {"id": f"{ctx.run_id}-a1", "action": "deep_search", "estimate": estimate,
                       "remaining": gate["remaining"], "reason": gate.get("reason", "")}
            decision = await self.r.wait_for(ctx, "WAIT_APPROVAL", "pending_approval", pending,
                                             "approval")
            go = decision == "approve"
        if go:
            try:
                await self.up.scout(query, self.scout_pages, ctx.run_id)
                await self.r.charge(ctx, pages=self.scout_pages)
                await self.store.emit(ctx.run_id, "tool",
                                      {"tool": "scout", "pages": self.scout_pages})
                items = await self.up.search(query, 30, ctx.run_id)
            except UpstreamError:  # continue with what we have; the verdict says what's missing
                log.warning("run %s: on-demand scout failed", ctx.run_id)
                ctx.flags.add("source_outage")  # thin evidence from an outage is not cached
        return items

    def _enough(self, items: list[dict[str, Any]]) -> bool:
        cards = {i["card_id"] for i in items}
        platforms = {i["source"] for i in items}
        return (len(cards) >= self.gate["min_sources"]
                and len(platforms) >= self.gate["min_platforms"])

    async def _score_all(self, ctx: Ctx, idea: dict[str, str], profile: dict[str, Any],
                         customer: str, names: tuple[str, ...] = SCORERS,
                         base: dict[str, dict[str, Any]] | None = None,
                         ) -> tuple[dict[str, dict[str, Any]], dict[str, Any], list[str]]:
        body = {"idea": idea, "profile": profile, "customer": customer, "run_id": ctx.run_id,
                "step_id": ctx.step_id}

        async def one(name: str) -> dict[str, Any] | None:
            try:
                return await self.up.score(name, body, ctx.run_id)
            except UpstreamError:
                return None  # that dimension abstains (M3 design §9)

        results = await asyncio.gather(*(one(n) for n in names))
        for res in results:  # what the scorers spent (hosted fallback, component step) counts
            if res is not None:
                await self.r.charge_usage(ctx, res.get("usage"))
        scores: dict[str, dict[str, Any]] = dict(base or {})
        extras: dict[str, Any] = {}
        ids: list[str] = []
        for name, res in zip(names, results, strict=True):
            if res is None:
                await self.store.emit(ctx.run_id, "tool", {"tool": name, "error": "unavailable"})
                ctx.flags.add("fallback_errored")  # a scorer and its fallback both failed
                for d in SCORER_DIMS[name]:
                    scores[d] = abstained(d, self.rubric_set, "scorer unavailable")
                continue
            for s in res["scores"]:
                scores[s["dimension"]] = s
            extras.update(res.get("extras") or {})
            ids += res.get("evidence_ids") or []
        for d in DIMENSIONS:  # a validator that skipped a dimension must not break the verdict
            if d not in scores:
                ctx.flags.add("validation_failed")
                scores[d] = abstained(d, self.rubric_set, "no score returned")
        return scores, extras, ids

    @staticmethod
    def _features(items: list[dict[str, Any]], extras: dict[str, Any]) -> dict[str, Any]:
        """Numbers from code: sources and platforms from the evidence that exists in the kb."""
        valid = {i["evidence_id"] for i in items}
        flags = [{**f, "evidence_ids": [e for e in f["evidence_ids"] if e in valid]}
                 for f in extras.get("risk_flags") or []]
        return {
            "n_sources": len({i["card_id"] for i in items}),
            "n_platforms": len({i["source"] for i in items}),
            "effort_hours": float(extras.get("effort_hours") or 0),
            "available_hours": float(extras.get("available_hours") or 0),
            "risk_flags": [f for f in flags if f["evidence_ids"]],
            "duplicate_candidate": extras.get("duplicate_candidate"),
        }

    async def _card(self, idea_id: str, version: int, run_id: str, verdict: dict[str, Any],
                    verdict_input: dict[str, Any], items: list[dict[str, Any]],
                    extras: dict[str, Any], idea: dict[str, str],
                    searched: list[dict[str, Any]],
                    carry: dict[str, Any] | None = None) -> dict[str, Any]:
        """`carry`: extra facts stored with the version (the profile and customer a re-run
        needs, a Discover idea's gap evidence)."""
        cited = {i for s in verdict["scores"] for i in s["evidence_ids"]}
        shown = [self._ev(i) for i in items if i["evidence_id"] in cited]
        result = {"verdict": verdict, "evidence": shown, "extras": extras, "idea": idea,
                  "n_searched": len(searched)}
        await self.store.save_verdict(idea_id, version, run_id, verdict)
        await self.store.set_structured(idea_id, version, {
            "verdict_input": verdict_input, "verdict": verdict, "evidence": shown,
            "extras": extras, "idea": idea, **(carry or {})})
        return result

    @staticmethod
    def _ev(i: dict[str, Any]) -> dict[str, Any]:
        # `evidence_id` is the shared contract's name; `id` stays for older readers.
        return {"evidence_id": i["evidence_id"], "id": i["evidence_id"], "card_id": i["card_id"],
                "source": i["source"], "quote": i["quote"], "url": i.get("url")}

    # ================= Discover (D§3.1) =================

    async def discover(self, ctx: Ctx, body: dict[str, Any]) -> dict[str, Any]:
        """REQUEST -> NICHES -> rounds { IDEATE -> GAP_ANALYSE -> SKEPTIC -> CRITIC -> PRUNE }
        -> VALIDATE each survivor -> RANK -> DONE. A round that removes nothing ends the loop."""
        cfg = self.r.budgets["discover"]
        profile, run_id = body["profile"], ctx.run_id
        want = min(int(body.get("count") or cfg["max_validate"]), int(cfg["max_validate"]))

        async with self.r.step(ctx, "NICHES", "analyst"):
            niches, gaps, evidence = await self._landscape(body, profile)
        if not evidence:
            raise RunStopped("FAILED", "no gaps with evidence were found for your interests")

        survivors: list[dict[str, Any]] = []
        dropped: list[dict[str, Any]] = []
        previous: list[dict[str, str]] = []
        rounds = 0
        for rounds in range(1, int(cfg["max_rounds"]) + 1):
            async with self.r.step(ctx, "IDEATE", "ideator"):
                made = await self.up.agents("/ideate", {
                    "run_id": run_id, "profile": profile, "count": want + 2,
                    "niches": [n["name"] for n in niches],
                    "gaps": [{"text": g["title"], "evidence_ids": g["evidence_ids"]} for g in gaps],
                    "evidence": evidence, "previous": previous[:6]}, run_id)
                fresh = [{**i, "id": f"gen_{uuid.uuid4().hex[:10]}"} for i in made["ideas"]]
                await self.r.charge_usage(ctx, made.get("usage"))
                dropped += [{**d, "round": rounds} for d in made.get("dropped", [])]
            if not fresh:
                break
            async with self.r.step(ctx, "GAP_ANALYSE", "gap_analyst"):
                gap_data = await self.up.agents("/gaps", {
                    "run_id": run_id, "ideas": [
                        {"id": i["id"], "title": i["title"], "one_liner": i["one_liner"]}
                        for i in fresh]}, run_id)
                await self.r.charge_usage(ctx, gap_data.get("usage"))
                extra = {r["idea_id"]: r for r in gap_data["results"]}
                for i in fresh:
                    i["added_gaps"] = extra.get(i["id"], {}).get("added_gaps", [])
                    i["missing_features"] = extra.get(i["id"], {}).get("missing_features", [])
            async with self.r.step(ctx, "SKEPTIC", "skeptic"):
                attacks = await self.up.agents("/skeptic", {
                    "run_id": run_id, "ideas": [
                        {"id": i["id"], "title": i["title"], "one_liner": i["one_liner"]}
                        for i in fresh]}, run_id)
                await self.r.charge_usage(ctx, attacks.get("usage"))
                by_idea = {r["idea_id"]: r["objections"] for r in attacks["results"]}
            async with self.r.step(ctx, "CRITIC", "critic"):
                for i in fresh:
                    i["objections"] = await self._critic(ctx, i["id"], by_idea.get(i["id"], []))
            async with self.r.step(ctx, "PRUNE", "m3"):
                removed = [i for i in fresh if self._defeated(i)]
                for i in removed:
                    why = next(o for o in i["objections"]
                               if o["accepted"] and o["severity"] == "high"
                               and o["dimension"] in DEFEATING)
                    dropped.append({"title": i["title"], "round": rounds,
                                    "reason": f"defeated on {why['dimension']}: {why['claim']}"})
                    previous.append({"title": i["title"], "objection": why["claim"]})
                survivors += [i for i in fresh if i not in removed]
            if not removed or len(survivors) >= want:
                break

        if not survivors:
            raise RunStopped("FAILED", "every idea was defeated by the evidence; try again later")
        ranked = await self._validate_survivors(ctx, body, survivors[:want])
        return {"ideas": ranked, "dropped": dropped, "rounds": rounds,
                "niches": [n["name"] for n in niches]}

    async def _landscape(self, body: dict[str, Any], profile: dict[str, Any]
                         ) -> tuple[list[dict[str, Any]], list[dict[str, Any]],
                                    list[dict[str, str]]]:
        interests = " ".join([body.get("niche") or "", *profile.get("interests", [])]).strip()
        niches = (await self.up.niches(interests, ", ".join(profile.get("skills", [])), 3))
        gaps: list[dict[str, Any]] = []
        for n in niches:
            gaps += await self.up.gaps(int(n["id"]), 4)
        ids = list(dict.fromkeys(i for g in gaps for i in g["evidence_ids"]))[:40]
        items = await self.up.evidence(ids)
        evidence = [{"id": i["evidence_id"], "source": i["source"], "quote": i["quote"]}
                    for i in items]
        have = {e["id"] for e in evidence}
        gaps = [{**g, "evidence_ids": [i for i in g["evidence_ids"] if i in have]} for g in gaps]
        return niches, [g for g in gaps if g["evidence_ids"]], evidence

    async def _critic(self, ctx: Ctx, idea_id: str,
                      objections: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Each objection goes to M12 /check; only evidence-backed ones count (D§5.3)."""
        if not objections:
            return []
        claims = [{"id": f"{idea_id}-o{n}", "text": o["claim"], "evidence_ids": o["evidence_ids"]}
                  for n, o in enumerate(objections)]
        checked, usage = await self.up.check(claims, ctx.run_id)
        await self.r.charge_usage(ctx, usage)
        if len(checked) != len(objections):  # M12 answered for a different number of claims
            raise UpstreamError("critic", "wrong number of results")
        return [{**o, "accepted": bool(c["supported"])} for o, c in zip(objections, checked,
                                                                          strict=True)]

    @staticmethod
    def _defeated(idea: dict[str, Any]) -> bool:
        return any(o["accepted"] and o["severity"] == "high" and o["dimension"] in DEFEATING
                   for o in idea["objections"])

    async def _validate_survivors(self, ctx: Ctx, body: dict[str, Any],
                                  survivors: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Each survivor becomes a real idea with its own Validate run; one at a time, because
        every validation spends the same hosted-model rate limit (M5)."""
        out = []
        for n, idea in enumerate(survivors, 1):
            async with self.r.step(ctx, "VALIDATE", "validate"):
                idea_id, child = f"idea_{uuid.uuid4().hex[:16]}", f"run_{uuid.uuid4().hex[:16]}"
                text = (f"{idea['title']}: {idea['one_liner']}\nFor {idea['target_user']}. "
                        f"Features: {'; '.join(idea['core_features'])}. {idea['why_now']}")
                await self.store.create_generated(body["user_id"], idea_id, child, idea["title"],
                                                  text, body.get("profile_version"))
                await self.store.emit(ctx.run_id, "tool", {
                    "tool": "validate", "idea": idea["title"], "n": n, "of": len(survivors),
                    "run_id": child})
                cctx = Ctx(child, "validate", within=ctx)  # one budget for the whole Discover run

                async def work(c: Ctx, idea_id: str = idea_id, text: str = text,
                               idea: dict[str, Any] = idea) -> dict[str, Any]:
                    return await self.validate(c, {
                        "idea_id": idea_id, "version": 1, "idea_text": text,
                        "profile": body["profile"], "interactive": False,
                        "carry": {"gap_evidence_ids": idea["gap_evidence_ids"]},
                        "intake": {"problem": idea["one_liner"][:500],
                                   "customer": idea["target_user"][:300]}})

                state, result = await self.r.execute(cctx, work)
            if state == "STOPPED_BUDGET":  # the user declined to go on: Discover stops too
                raise RunStopped("STOPPED_BUDGET",
                                 str(result.get("error", "stopped at the budget")))
            v = result.get("verdict") or {}
            out.append({
                "idea_id": idea_id, "version": 1, "run_id": child, "state": state,
                "title": idea["title"], "one_liner": idea["one_liner"],
                "reason": idea["one_liner"],  # the Discover list shows this line
                "target_user": idea["target_user"], "core_features": idea["core_features"],
                "why_now": idea["why_now"], "added_gaps": idea["added_gaps"],
                "gap_evidence_ids": idea["gap_evidence_ids"],  # every idea cites its gap (D§4 M8)
                "missing_features": idea["missing_features"],
                "objections": [o for o in idea["objections"]],
                "verdict": v.get("verdict"), "score": v.get("score"),
                "stability": v.get("stability"), "confidence": v.get("confidence"),
            })
        order = {"GO": 0, "PIVOT": 1, "NO-GO": 2, "INSUFFICIENT_EVIDENCE": 3}
        return sorted(out, key=lambda r: (order.get(r["verdict"] or "", 4), -(r["score"] or 0)))

    # ================= Challenge (U8) =================

    async def challenge(self, ctx: Ctx, idea_id: str, body: dict[str, Any]) -> dict[str, Any]:
        version, dim = int(body["version"]), body["dimension"]
        saved = await self._saved(idea_id, version)
        vin, evidence = saved["verdict_input"], saved.get("evidence", [])
        score = next((s for s in vin["scores"] if s["dimension"] == dim), None)
        if score is None:
            raise RunStopped("FAILED", f"that version has no {dim} score to challenge")
        async with self.r.step(ctx, "SKEPTIC", "agents"):
            data = await self.up.agents("/skeptic", {
                "idea": saved["idea"], "dimension": dim, "score": score,
                "evidence": evidence, "run_id": ctx.run_id}, ctx.run_id)
            await self.r.charge_usage(ctx, data.get("usage"))
            objections = data.get("objections") or []
            if not objections:
                return {"verdict": saved["verdict"], "applied": [], "ignored": [],
                        "evidence": evidence, "note": "no objection was raised"}
            index = int(body.get("claim_index", 0))
            if not 0 <= index < len(objections):  # never silently pick a different objection
                raise RunStopped("FAILED", f"there is no objection number {index + 1}")
            chosen = objections[index]
        async with self.r.step(ctx, "CRITIC", "critic"):
            results, usage = await self.up.check(
                [{"id": chosen["objection_id"], "text": chosen["claim"],
                  "evidence_ids": chosen["evidence_ids"]}], ctx.run_id)
            await self.r.charge_usage(ctx, usage)
            checked = results[0]
        if not checked["supported"]:  # unsupported objections are discarded (D§5.3)
            return {"verdict": saved["verdict"], "applied": [],
                    "ignored": [{"objection_id": chosen["objection_id"],
                                 "reason": checked["reason"]}],
                    "evidence": evidence, "objection": chosen, "check": checked}
        async with self.r.step(ctx, "CHALLENGE", "verdict"):
            applied = await self.up.challenge_apply({
                "verdict_input": vin,
                "accepted_objections": [{
                    "objection_id": chosen["objection_id"], "dimension": dim,
                    "evidence_ids": checked["valid_ids"], "claim": chosen["claim"]}],
            }, ctx.run_id)
        verdict = applied["verdict"]
        async with self.r.step(ctx, "CARD", "m3"):
            vin = {**vin, "scores": verdict["scores"], "run_id": ctx.run_id}
            await self.store.save_verdict(idea_id, version, ctx.run_id, verdict)
            await self.store.set_structured(idea_id, version, {**saved, "verdict_input": vin,
                                                               "verdict": verdict})
        return {"verdict": verdict, "applied": applied["applied"],
                "ignored": applied["ignored"], "objection": chosen, "check": checked,
                "evidence": evidence}

    # ================= What-if (U7) =================

    async def whatif(self, ctx: Ctx, idea_id: str, body: dict[str, Any]) -> dict[str, Any]:
        base, new_version = int(body["version"]), int(body["new_version"])
        saved = await self._saved(idea_id, base)
        options = saved["verdict"].get("what_would_make_go") or []
        idx = int(body["change_index"])
        if not 0 <= idx < len(options):
            raise RunStopped("FAILED", "that change is not on the list for this verdict")
        option = options[idx]
        vin = saved["verdict_input"]
        async with self.r.step(ctx, "WHATIF", "m3"):
            by_dim = {c["dimension"]: c["to_score"] for c in option["changes"]}
            scores = [{**s, "score": by_dim.get(s["dimension"], s["score"])}
                      for s in vin["scores"]]
            new_in = {**vin, "scores": scores, "version": new_version, "run_id": ctx.run_id}
        async with self.r.step(ctx, "VERDICT", "verdict"):
            verdict = await self.up.verdict(new_in, ctx.run_id)
        async with self.r.step(ctx, "CARD", "m3"):
            await self.store.save_verdict(idea_id, new_version, ctx.run_id, verdict)
            result = {"verdict": verdict, "evidence": saved.get("evidence", []),
                      "extras": saved.get("extras", {}), "idea": saved.get("idea", {}),
                      "applied_change": option["change"], "base_version": base}
            await self.store.set_structured(idea_id, new_version, {
                **saved, "verdict_input": new_in, "verdict": verdict})
            return result

    async def _saved(self, idea_id: str, version: int) -> dict[str, Any]:
        saved = await self.store.structured(idea_id, version)
        if not saved or "verdict_input" not in saved:
            raise RunStopped("FAILED", "that version has no saved verdict; validate it first")
        return saved


def load_yaml(path: Any) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path}: not a mapping")
    return doc
