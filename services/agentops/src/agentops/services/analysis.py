"""Pure functions over trace records: run tree, dashboard numbers, PSI, drift report,
replay cassettes. No I/O, so each is tested directly."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

VERDICTS = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")
LOW_COVERAGE = 10  # niches with fewer cards are flagged (M6 design §6)


def run_tree(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Nest records under the record whose step_id is their parent_step (G§7 trace tree).
    Records whose parent is missing are roots, so a lost record never hides its children."""
    records = sorted(records, key=lambda r: (r["ts"], r["step_id"]))
    nodes = [{**r, "children": []} for r in records]
    by_step: dict[int, dict[str, Any]] = {}
    for n in nodes:
        by_step.setdefault(n["step_id"], n)  # first record of a step owns its children
    roots = []
    for n in nodes:
        parent = by_step.get(n["parent_step"]) if n.get("parent_step") is not None else None
        if parent is not None and parent is not n:
            parent["children"].append(n)
        else:
            roots.append(n)
    return roots


def _pct(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, math.ceil(q * len(s)) - 1)]


def summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Dashboard numbers from trace records (G§7). What each number reads:
    - latency per agent: latency_ms of tool_call and llm_call records, grouped by agent
    - cache hit rate: cache_hit over tool_call + llm_call records
    - fallback rate: fallback over llm_call records; the scorer (agent contains "scorer")
      separately, since a scorer fallback means the fine-tuned model failed
    - approvals: decision records with tool == "approval", counted by output.decision
    - blocked injections: sum of output.sanitised_count on M5 `fetch` tool_call records
    """
    calls = [r for r in records if r.get("kind") in ("tool_call", "llm_call")]
    lat: dict[str, list[float]] = defaultdict(list)
    for r in calls:
        lat[r["agent"]].append(float(r.get("latency_ms") or 0))
    llm = [r for r in records if r.get("kind") == "llm_call"]
    scorer = [r for r in llm if "scorer" in r["agent"]]
    others = [r for r in llm if "scorer" not in r["agent"]]

    def rate(rs: list[dict[str, Any]], key: str) -> float | None:
        return sum(bool(r.get(key)) for r in rs) / len(rs) if rs else None

    approvals: Counter[str] = Counter()
    blocked = 0
    for r in records:
        raw = r.get("output")
        out: dict[str, Any] = raw if isinstance(raw, dict) else {}
        if r.get("kind") == "decision" and r.get("tool") == "approval":
            approvals[str(out.get("decision", "unknown"))] += 1
        if r.get("kind") == "tool_call" and r.get("tool") == "fetch":
            blocked += int(out.get("sanitised_count") or 0)
    return {
        "latency_ms": {a: {"p50": _pct(v, 0.5), "p95": _pct(v, 0.95), "n": len(v)}
                       for a, v in sorted(lat.items())},
        "cache_hit_rate": rate(calls, "cache_hit"),
        "fallback_rate": {"scorer": rate(scorer, "fallback"), "agents": rate(others, "fallback")},
        "approvals": dict(approvals),
        "blocked_injections": blocked,
        "n_records": len(records),
    }


def psi(current: list[str], previous: list[str], eps: float = 1e-4) -> float | None:
    """Population stability index of the verdict distribution; None if a window is empty."""
    if not current or not previous:
        return None
    total = 0.0
    for v in VERDICTS:
        a = max(current.count(v) / len(current), eps)
        b = max(previous.count(v) / len(previous), eps)
        total += (a - b) * math.log(a / b)
    return total


def drift_report(stats: dict[str, Any] | None, verdicts_newest_first: list[str],
                 today: str) -> tuple[str, dict[str, Any]]:
    """Markdown + data: freshness per source, niche coverage, verdict PSI (last 50 vs
    the 50 before). `stats` is M6 GET /stats, or None if M6 was unreachable."""
    cur, prev = verdicts_newest_first[:50], verdicts_newest_first[50:100]
    value = psi(cur, prev)
    lines = [f"# Drift report {today}", "", "## Freshness per source", ""]
    if stats is None:
        lines.append("Knowledge base unreachable: freshness and coverage not measured.")
        low: list[str] = []
    else:
        lines += ["| Source | Cards | Age p50 (days) | Age p90 (days) |", "|---|---|---|---|"]
        for src, s in sorted(stats.get("sources", {}).items()):
            lines.append(f"| {src} | {s['count']} | {s['age_p50_days']:.1f} "
                         f"| {s['age_p90_days']:.1f} |")
        niches = stats.get("niches", {})
        low = sorted(n for n, c in niches.items() if c < LOW_COVERAGE)
        lines += ["", "## Niche coverage", "",
                  f"{len(niches)} niches; {len(low)} with fewer than {LOW_COVERAGE} cards"
                  + (f": {', '.join(low)}" if low else "."),
                  f"Index version: {stats.get('index_ver')}"]
    lines += ["", "## Verdict distribution", "",
              "| Verdict | Last 50 | Previous 50 |", "|---|---|---|"]
    for v in VERDICTS:
        lines.append(f"| {v} | {cur.count(v)} | {prev.count(v)} |")
    psi_text = f"{value:.3f}" if value is not None else "n/a (fewer than two windows)"
    lines += ["", f"PSI: {psi_text} (> 0.25 is a large shift)", ""]
    data = {"date": today, "psi": value, "low_coverage_niches": low,
            "kb_reachable": stats is not None}
    return "\n".join(lines), data


def cassette(run_id: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    """Recorded llm_call and tool_call outputs of one run, keyed by step id, in step order:
    what M3's replay mode reads instead of calling models and tools (G§7)."""
    steps: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in sorted(records, key=lambda r: (r["step_id"], r["ts"])):
        if r.get("kind") in ("llm_call", "tool_call"):
            steps[str(r["step_id"])].append({
                "kind": r["kind"], "agent": r["agent"], "tool": r.get("tool"),
                "model": r.get("model"), "output": r.get("output"), "error": r.get("error"),
            })
    return {"run_id": run_id, "steps": dict(steps)}
