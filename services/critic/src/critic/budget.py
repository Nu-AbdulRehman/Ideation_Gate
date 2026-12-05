"""Budget gate (M12 design §6, U4): can this action run, or does the user decide first?
The run's spend comes from M3 (it owns the run record); limits are config/budgets.yaml."""

from __future__ import annotations

from typing import Any, Literal

Decision = Literal["ok", "needs_approval", "deny"]
KEYS = ("pages", "tokens", "usd")


def remaining(per_run: dict[str, Any], spent: dict[str, float]) -> dict[str, float]:
    limit = {"pages": per_run["max_pages"], "tokens": per_run["max_tokens"],
             "usd": per_run["max_cost_usd"]}
    return {k: round(max(0.0, limit[k] - spent.get(k, 0.0)), 6) for k in KEYS}


def decide(cfg: dict[str, Any], spent: dict[str, float],
           estimate: dict[str, float]) -> tuple[Decision, dict[str, float], str]:
    left = remaining(cfg["per_run"], spent)
    if any(left[k] <= 0 for k in KEYS):  # a limit is already used up: nothing can run
        return "deny", left, "the run's budget is spent"
    over_budget = [k for k in KEYS if estimate.get(k, 0.0) > left[k]]
    if over_budget:
        return "needs_approval", left, f"estimate exceeds what is left: {', '.join(over_budget)}"
    if estimate.get("pages", 0.0) > cfg["approval_over_pages"]:
        return "needs_approval", left, f"more than {cfg['approval_over_pages']} pages to fetch"
    return "ok", left, "within budget"
