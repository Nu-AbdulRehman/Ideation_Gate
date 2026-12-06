from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import psycopg

NOW = datetime.now(UTC)


def rec(step, parent=None, **kw):
    base = {"run_id": "run_1", "step_id": step, "parent_step": parent, "agent": "orchestrator",
            "kind": "decision", "ts": (NOW + timedelta(seconds=step)).isoformat()}
    return {**base, **kw}


def test_trace_is_stored_indexed_and_served_as_tree(client, dsn, tmp_path):
    batch = [
        rec(0, output={"state": "INTAKE"}),
        rec(1, 0, agent="demand_scorer", kind="llm_call", tokens_in=800, tokens_out=100,
            cost_usd=0.001, latency_ms=900, model="scorer-lora@v1"),
        rec(2, 1, agent="tools", kind="tool_call", tool="fetch", cache_hit=True,
            latency_ms=50, output={"status": 200, "sanitised_count": 2}),
        rec(3, 0, output={"state": "DONE"}),
    ]
    assert client.post("/trace", json={"records": batch}).status_code == 202

    files = list((tmp_path / "traces").glob("*.jsonl"))
    lines = [json.loads(x) for f in files for x in f.read_text().splitlines()]
    assert len(lines) == 4

    with psycopg.connect(dsn) as c:
        row = c.execute("SELECT n_steps, cost_usd, tokens_in, cache_hits, status "
                        "FROM traces_index WHERE run_id='run_1'").fetchone()
    assert row == (4, 0.001, 800, 1, "done")

    tree = client.get("/runs/run_1/trace").json()["tree"]
    assert [n["step_id"] for n in tree] == [0]
    kids = tree[0]["children"]
    assert [k["step_id"] for k in kids] == [1, 3]
    assert kids[0]["children"][0]["step_id"] == 2


def test_index_accumulates_across_batches(client, dsn):
    client.post("/trace", json={"records": [rec(0, cost_usd=0.002)]})
    client.post("/trace", json={"records": [rec(1, cost_usd=0.003, error="timeout")]})
    with psycopg.connect(dsn) as c:
        row = c.execute("SELECT n_steps, round(cost_usd::numeric, 4), errors, status "
                        "FROM traces_index").fetchone()
    assert row[0] == 2 and float(row[1]) == 0.005 and row[2] == 1 and row[3] == "running"


def test_unknown_run_is_404(client):
    assert client.get("/runs/nope/trace").status_code == 404


def test_batch_limits_and_validation(client):
    assert client.post("/trace", json={"records": []}).status_code == 422
    too_many = [rec(i) for i in range(501)]
    assert client.post("/trace", json={"records": too_many}).status_code == 422
    assert client.post("/trace", json={"records": [rec(0, kind="hack")]}).status_code == 422


def test_summary_and_dashboard(client):
    batch = [
        rec(1, agent="demand_scorer", kind="llm_call", latency_ms=800, fallback=True),
        rec(2, agent="ideator", kind="llm_call", latency_ms=1200),
        rec(3, agent="tools", kind="tool_call", tool="fetch", latency_ms=40, cache_hit=True,
            output={"sanitised_count": 3}),
        rec(4, tool="approval", output={"decision": "approve"}),
        rec(5, cost_usd=0.01, output={"state": "DONE"}),
    ]
    client.post("/trace", json={"records": batch})
    s = client.get("/summary").json()
    assert s["fallback_rate"] == {"scorer": 1.0, "agents": 0.0}
    assert abs(s["cache_hit_rate"] - 1 / 3) < 1e-9
    assert s["blocked_injections"] == 3
    assert s["approvals"] == {"approve": 1}
    assert s["runs_by_status"] == {"done": 1}
    assert abs(s["cost_per_verdict"] - 0.01) < 1e-9
    page = client.get("/dashboard")
    assert page.status_code == 200 and "Cost per verdict" in page.text
    assert "<script" not in page.text and "http" not in page.text.split("<body>")[1]


def test_registry_lists_only_versioned_files(client):
    reg = client.get("/registry").json()
    assert [r["file"] for r in reg] == ["rubrics/risk@v1.yaml"]
    assert reg[0]["version"] == 1 and len(reg[0]["sha256"]) == 64


def test_drift_report_with_kb_and_psi(client, dsn, kb_stats):
    with psycopg.connect(dsn) as c:
        c.execute("CREATE TABLE verdicts (verdict text, created_at timestamptz)")
        for i in range(100):  # older 50 all GO, newest 50 all NO-GO
            v = "NO-GO" if i >= 50 else "GO"
            c.execute("INSERT INTO verdicts VALUES (%s, %s)", (v, NOW + timedelta(minutes=i)))
    out = client.post("/drift").json()
    assert out["kb_reachable"] and out["low_coverage_niches"] == ["2"]
    assert out["psi"] > 0.25
    assert "| hackernews | 900 |" in out["markdown"]
    assert client.get("/drift/latest").text == out["markdown"]


def test_drift_survives_kb_outage_and_missing_verdicts(client, kb_stats):
    kb_stats["value"] = None
    out = client.post("/drift").json()
    assert out["kb_reachable"] is False and out["psi"] is None
    assert "unreachable" in out["markdown"]


def test_ready_checks_postgres(client):
    assert client.get("/ready").json() == {"status": "ready"}


def test_run_status_comes_from_the_gateways_runs_table(client, dsn):
    """M3 records a run's end state in M2's `runs`, not in a trace, so without this every run
    stayed 'running' on the dashboard and cost per verdict averaged over 0 runs."""
    with psycopg.connect(dsn) as c:
        c.execute("CREATE TABLE runs (id text PRIMARY KEY, state text)")
        c.execute("INSERT INTO runs VALUES ('run_a', 'DONE'), ('run_b', 'FAILED')")
    client.post("/trace", json={"records": [
        rec(1, run_id="run_a", cost_usd=0.02), rec(2, run_id="run_b", cost_usd=0.5),
        rec(3, run_id="run_c")]})  # run_c: no gateway row yet
    s = client.get("/summary").json()
    assert s["runs_by_status"] == {"done": 1, "failed": 1, "running": 1}
    assert abs(s["cost_per_verdict"] - 0.02) < 1e-9 and s["verdict_runs"] == 1
