"""Hard gates (D§5.2), checked first and in this fixed order. A failed gate decides the verdict."""

from __future__ import annotations

from dataclasses import dataclass

from verdict.engine.numbers import D, fmt
from verdict.engine.rules import VerdictConfig
from verdict.schemas import VerdictInput, VerdictLabel

GATE_ORDER = ("evidence", "feasibility", "risk", "duplicate")


@dataclass(frozen=True)
class GateResult:
    name: str
    passed: bool
    detail: str
    verdict_on_fail: VerdictLabel


def _evidence(inp: VerdictInput, cfg: VerdictConfig) -> GateResult:
    f, rule = inp.features, cfg.evidence_gate
    passed = f.n_sources >= rule.min_sources and f.n_platforms >= rule.min_platforms
    found = f"{f.n_sources} independent sources on {f.n_platforms} platforms"
    detail = (
        found
        if passed
        else f"found {found}; need at least {rule.min_sources} sources on "
        f"{rule.min_platforms} platforms"
    )
    return GateResult("evidence", passed, detail, "INSUFFICIENT_EVIDENCE")


def _feasibility(inp: VerdictInput, _cfg: VerdictConfig) -> GateResult:
    effort, available = D(inp.features.effort_hours), D(inp.features.available_hours)
    passed = effort <= available
    if passed:
        detail = f"needs about {fmt(effort)} h of {fmt(available)} h available"
    else:
        detail = (
            f"needs about {fmt(effort)} h but only {fmt(available)} h are available: "
            f"{fmt(effort - available)} h short"
        )
    return GateResult("feasibility", passed, detail, "NO-GO")


def _risk(inp: VerdictInput, cfg: VerdictConfig) -> GateResult:
    flags = inp.features.risk_flags
    blockers = [fl for fl in flags if fl.flag in cfg.blocker_flags]
    if blockers:
        named = "; ".join(
            f"{b.flag} blocker"
            + (f" ({b.note})" if b.note else "")
            + f" [evidence: {', '.join(b.evidence_ids)}]"
            for b in blockers
        )
        return GateResult("risk", False, named, "NO-GO")
    others = ", ".join(fl.flag for fl in flags)
    detail = f"no blocker; non-blocking flags: {others}" if others else "no legal or safety blocker"
    return GateResult("risk", True, detail, "NO-GO")


def _duplicate(inp: VerdictInput, cfg: VerdictConfig) -> GateResult:
    cand = inp.features.duplicate_candidate
    if cand is None or not cand.same_customer:
        return GateResult("duplicate", True, "no same-user clone found", "NO-GO")
    diff = inp.score_map()["differentiation"].score
    need = cfg.duplicate_gate.min_differentiation
    product = f"{cand.product_name} ({cand.card_id}, similarity {cand.similarity:.2f})"
    if diff is not None and D(diff) >= need:
        return GateResult(
            "duplicate",
            True,
            f"similar to {product} but differentiation {fmt(D(diff))} >= {fmt(need)}",
            "NO-GO",
        )
    have = "abstained" if diff is None else fmt(D(diff))
    return GateResult(
        "duplicate",
        False,
        f"same core features for the same user as {product}; differentiation {have}, "
        f"needs {fmt(need)}",
        "NO-GO",
    )


def check_gates(inp: VerdictInput, cfg: VerdictConfig) -> list[GateResult]:
    """All four gates in D§5.2 order. The first failure decides; the rest are still reported."""
    return [_evidence(inp, cfg), _feasibility(inp, cfg), _risk(inp, cfg), _duplicate(inp, cfg)]


def first_failure(results: list[GateResult]) -> GateResult | None:
    return next((r for r in results if not r.passed), None)


__all__ = ["GATE_ORDER", "GateResult", "check_gates", "first_failure"]
