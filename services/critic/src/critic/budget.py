"""Budget gate (M12 design §6, U4): can this action run, or does the user decide first?
The run's spend comes from M3 (it owns the run record); limits are config/budgets.yaml.
Over budget never means a silent stop: the answer is `needs_approval` and the user decides
(CLAUDE.md §1.10)."""

from __future__ import annotations

from typing import Any, Literal

Decision = Literal["ok", "needs_approval"]
KEYS = ("pages", "tokens", "usd", "steps", "llm_calls")
LIMITS = {"pages": "max_pages", "tokens": "max_tokens", "usd": "max_cost_usd",
          "steps": "max_steps", "llm_calls": "max_llm_calls"}


def remaining(per_run: dict[str, Any], spent: dict[str, float]) -> dict[str, float]:
    return {k: round(max(0.0, per_run[LIMITS[k]] - spent.get(k, 0.0)), 6) for k in KEYS}


def decide(cfg: dict[str, Any], spent: dict[str, float],
           estimate: dict[str, float]) -> tuple[Decision, dict[str, float], str]:
    left = remaining(cfg["per_run"], spent)
    used_up = [k for k in KEYS if left[k] <= 0]
    if used_up:  # a limit is already used up: the user decides whether to go on
        return "needs_approval", left, f"the run's budget is spent: {', '.join(used_up)}"
    over_budget = [k for k in KEYS if estimate.get(k, 0.0) > left[k]]
    if over_budget:
        return "needs_approval", left, f"estimate exceeds what is left: {', '.join(over_budget)}"
    if estimate.get("pages", 0.0) > cfg["approval_over_pages"]:
        return "needs_approval", left, f"more than {cfg['approval_over_pages']} pages to fetch"
    return "ok", left, "within budget"
