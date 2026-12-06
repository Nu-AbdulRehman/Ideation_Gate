"""Server-rendered dashboard (G§7): plain HTML and CSS bars, no scripts and no third-party
assets, so the browser loads nothing from outside the cluster."""

from __future__ import annotations

from html import escape
from typing import Any

CSS = """
body{font:14px system-ui,sans-serif;margin:24px;color:#1d2433;background:#f7f8fa}
h1{font-size:20px} h2{font-size:15px;margin-top:28px}
.tiles{display:flex;flex-wrap:wrap;gap:12px}
.tile{background:#fff;border:1px solid #dde1e8;border-radius:8px;
  padding:12px 16px;min-width:170px}
.k{color:#5b6475;font-size:12px}
.v{font-size:24px;font-weight:600} .n{color:#5b6475;font-size:11px}
table{border-collapse:collapse;background:#fff}
td,th{border:1px solid #dde1e8;padding:4px 10px;text-align:left}
td:nth-child(5){width:220px} .bar{height:10px;background:#3b6fd8;border-radius:2px}
"""


def _fmt(v: float | None, pct: bool = False, money: bool = False) -> str:
    if v is None:
        return "–"
    if pct:
        return f"{v * 100:.1f} %"
    return f"${v:.4f}" if money else f"{v:.0f}"


def render(s: dict[str, Any]) -> str:
    lat = s["latency_ms"]
    top = max((v["p95"] for v in lat.values()), default=1.0) or 1.0
    rows = "".join(
        f"<tr><td>{escape(a)}</td><td>{v['n']}</td><td>{v['p50']:.0f}</td>"
        f"<td>{v['p95']:.0f}</td><td><div class=bar style='width:{100 * v['p95'] / top:.0f}%'>"
        f"</div></td></tr>"
        for a, v in lat.items())
    status = "".join(f"<tr><td>{escape(k)}</td><td>{n}</td></tr>"
                     for k, n in sorted(s["runs_by_status"].items()))
    appr = "".join(f"<tr><td>{escape(k)}</td><td>{n}</td></tr>"
                   for k, n in sorted(s["approvals"].items())) or "<tr><td>none</td><td>0</td></tr>"
    fb = s["fallback_rate"]
    tiles = [
        ("Cost per verdict", _fmt(s["cost_per_verdict"], money=True),
         f"mean over {s['verdict_runs']} finished runs"),
        ("Cache hit rate", _fmt(s["cache_hit_rate"], pct=True), "tool and model calls"),
        ("Scorer fallback rate", _fmt(fb["scorer"], pct=True), "fine-tuned model → hosted"),
        ("Agent fallback rate", _fmt(fb["agents"], pct=True), "primary → fallback"),
        ("Blocked injections", str(s["blocked_injections"]), "sentences removed by M5"),
    ]
    tile_html = "".join(f"<div class=tile><div class=k>{k}</div><div class=v>{v}</div>"
                        f"<div class=n>{n}</div></div>" for k, v, n in tiles)
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>AgenticOps dashboard</title><style>{CSS}</style></head><body>
<h1>AgenticOps dashboard</h1>
<p>From {s['n_records']} trace records in the last {s['days']} days.</p>
<div class=tiles>{tile_html}</div>
<h2>Latency per agent (ms)</h2>
<table><tr><th>Agent</th><th>Calls</th><th>p50</th><th>p95</th><th>p95 bar</th></tr>{rows}</table>
<h2>Approvals</h2><table><tr><th>Decision</th><th>Count</th></tr>{appr}</table>
<h2>Runs by status</h2><table><tr><th>Status</th><th>Runs</th></tr>{status}</table>
</body></html>"""
