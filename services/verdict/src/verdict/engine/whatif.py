"""What would make this GO (D§5.3): the smallest score raise that gives a *stable* GO.

Numbers only. M3 turns each dimension into advice text from the agents.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations

from verdict.engine.core import Core, evaluate_core
from verdict.engine.numbers import FIVE, D, fmt, fmt_score
from verdict.engine.rules import VerdictConfig
from verdict.schemas import DIMENSIONS, Dimension, VerdictInput


@dataclass(frozen=True)
class Option:
    raises: tuple[tuple[Dimension, Decimal, Decimal], ...]  # (dimension, from, to)
    total_raise: Decimal
    score: Decimal

    @property
    def text(self) -> str:
        return " and ".join(
            f"raise {d} from {fmt_score(a)} to {fmt_score(b)}" for d, a, b in self.raises
        )


def _targets(start: Decimal, cfg: VerdictConfig) -> list[Decimal]:
    """start + step, + 2 x step, ... up to + max_raise, capped at 5, no repeats."""
    out: list[Decimal] = []
    k = 1
    while cfg.whatif.step * k <= cfg.whatif.max_raise:
        t = min(FIVE, start + cfg.whatif.step * k)
        if t > start and t not in out:
            out.append(t)
        k += 1
    return out


def _try(inp: VerdictInput, cfg: VerdictConfig, raises: dict[Dimension, Decimal]) -> Core:
    cur = inp.score_map()
    updates = {d: cur[d].model_copy(update={"score": float(v)}) for d, v in raises.items()}
    return evaluate_core(inp.with_scores(updates), cfg)


def _rank(options: list[Option]) -> list[Option]:
    return sorted(
        options,
        key=lambda o: (o.total_raise, -o.score, [DIMENSIONS.index(d) for d, _, _ in o.raises]),
    )


def what_would_make_go(
    inp: VerdictInput, cfg: VerdictConfig, base: Core
) -> tuple[list[Option], str | None]:
    if base.stable_go:
        return [], "already a stable GO"
    if base.failed_gate is not None and base.failed_gate.name != "duplicate":
        g = base.failed_gate
        return [], f"the {g.name} gate failed ({g.detail}); raising scores cannot change that"
    if base.low_confidence:
        return [], f"{base.missing}; more evidence is needed, not higher scores"

    scores = inp.score_map()
    start = {d: D(s.score) for d, s in scores.items() if s.score is not None}
    candidates = [d for d in DIMENSIONS if d in start]

    singles: list[Option] = []
    for d in candidates:
        for t in _targets(start[d], cfg):
            core = _try(inp, cfg, {d: t})
            if core.stable_go:
                assert core.classification is not None
                singles.append(Option(((d, start[d], t),), t - start[d], core.classification.score))
                break  # smallest raise for this dimension
    if singles:
        return _rank(singles)[: cfg.whatif.max_results], None

    pairs: list[Option] = []
    for d1, d2 in combinations(candidates, 2):
        best: Option | None = None
        for t1 in _targets(start[d1], cfg):
            for t2 in _targets(start[d2], cfg):
                total = (t1 - start[d1]) + (t2 - start[d2])
                if best is not None and total > best.total_raise:
                    continue
                core = _try(inp, cfg, {d1: t1, d2: t2})
                if core.stable_go:
                    assert core.classification is not None
                    opt = Option(
                        ((d1, start[d1], t1), (d2, start[d2], t2)), total, core.classification.score
                    )
                    if best is None or _rank([opt, best])[0] is opt:
                        best = opt
        if best is not None:
            pairs.append(best)
    if pairs:
        return _rank(pairs)[: cfg.whatif.max_results], None
    return [], (
        f"no raise of up to {fmt(cfg.whatif.max_raise)} points on one or two dimensions "
        "gives a stable GO"
    )
