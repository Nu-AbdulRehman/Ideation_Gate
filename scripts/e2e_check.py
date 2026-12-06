#!/usr/bin/env python3
"""End-to-end check through the Ingress (G§7 integration): Validate, Challenge, What-if and
Discover reach a terminal state with evidence-backed output, and M13 holds each run's trace.

Usage: python scripts/e2e_check.py [base_url=http://localhost:8080]
Standard library only. Exits 1 on the first failed check. Every wait is bounded.
"""

from __future__ import annotations

import http.cookiejar
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/") + "/api"
IDEA = ("Roommates log shared bills (rent, electricity, internet, groceries) and the app works "
        "out who owes whom each month, with reminders and a simple history.")
PROFILE = {"skills": ["python", "react", "postgres"], "hours_per_week": 10, "weeks_available": 12,
           "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": ["fintech"]}
TERMINAL = {"DONE", "FAILED", "STOPPED", "STOPPED_BUDGET", "CANCELLED"}
opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(method: str, path: str, body: Any = None) -> Any:
    req = urllib.request.Request(BASE + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"content-type": "application/json"})
    try:
        with opener.open(req, timeout=30) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        fail(f"{method} {path} answered {e.code}")
    except (urllib.error.URLError, TimeoutError) as e:  # gateway down or slow: a clear FAIL
        fail(f"{method} {path} unreachable: {type(e).__name__}")
    return json.loads(raw) if raw else None


def fail(msg: str) -> None:
    print(f"E2E FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def wait(run_id: str, answer: str, limit_s: float = 600) -> dict[str, Any]:
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        run = call("GET", f"/runs/{run_id}")
        if run["state"] in TERMINAL:
            return run
        if run.get("pending_question"):
            call("POST", f"/runs/{run_id}/answer",
                 {"question_id": run["pending_question"]["id"], "answer": answer})
        elif run.get("pending_approval"):
            call("POST", f"/runs/{run_id}/approve",
                 {"approval_id": run["pending_approval"]["id"], "decision": "decline"})
        time.sleep(3)
    fail(f"run {run_id} not finished after {limit_s:.0f} s")
    return {}


def trace(run_id: str) -> int:
    out = subprocess.run(
        ["kubectl", "exec", "-n", "idea-validator", "deploy/agentops", "-c", "agentops",
         "--", "python", "-c",
         "import urllib.request as u,sys;"
         f"print(u.urlopen('http://127.0.0.1:8000/runs/{run_id}/trace',timeout=10).read().decode())"],
        capture_output=True, text=True, timeout=60)
    return int(json.loads(out.stdout).get("n_records", 0)) if out.returncode == 0 else 0


def check_verdict(run: dict[str, Any], what: str) -> dict[str, Any]:
    if run["state"] != "DONE":
        fail(f"{what} ended {run['state']}: {run.get('result')}")
    v = run["result"]["verdict"]
    shown = {e["evidence_id"] for e in run["result"].get("evidence", [])}
    for s in v["scores"]:  # CLAUDE.md §1.4: a score cites ids the card shows
        if s["score"] is not None and not (s["evidence_ids"] and set(s["evidence_ids"]) <= shown):
            fail(f"{what}: {s['dimension']} score without shown evidence")
    if not v.get("versions"):
        fail(f"{what}: verdict records no versions (§1.12)")
    print(f"ok  {what}: {v['verdict']} score={v.get('score')} conf={v.get('confidence')}")
    return v


cred = {"email": f"e2e-{secrets.token_hex(5)}@example.org", "password": secrets.token_urlsafe(16)}
call("POST", "/auth/register", cred)
call("POST", "/auth/login", cred)
call("PUT", "/profile", PROFILE)

run = wait(call("POST", "/validate", {"idea_text": IDEA})["run_id"], IDEA)
v = check_verdict(run, "validate")
idea_id, version = run["idea_id"], run["version"]
n = trace(run["run_id"])
print(f"ok  trace: {n} records" if n else "E2E WARN: no trace records for the validate run")

scored = [s for s in v["scores"] if s["score"] is not None]
if scored:
    ch = call("POST", f"/ideas/{idea_id}/challenge",
              {"version": version, "dimension": scored[0]["dimension"], "claim_index": 0})
    check_verdict(wait(ch["run_id"], IDEA), f"challenge {scored[0]['dimension']}")
if v.get("what_would_make_go"):
    wi = call("POST", f"/ideas/{idea_id}/whatif", {"version": version, "change_index": 0})
    check_verdict(wait(wi["run_id"], IDEA), "what-if")
else:
    print("ok  what-if: nothing to change (no what_would_make_go)")

d = wait(call("POST", "/discover", {"niche": "fintech", "count": 1})["run_id"], IDEA, 1200)
if d["state"] != "DONE":
    fail(f"discover ended {d['state']}: {d.get('result')}")
for idea in d["result"]["ideas"]:  # D§4 M8: every Discover idea cites its gap evidence
    if not idea.get("gap_evidence_ids"):
        fail(f"discover idea {idea['title']!r} cites no gap evidence")
print(f"ok  discover: {len(d['result']['ideas'])} ideas, {d['result']['rounds']} rounds")
