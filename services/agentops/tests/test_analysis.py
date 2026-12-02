from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from agentops.replay import main as replay_main
from agentops.services.analysis import cassette, psi, run_tree

ROOT = Path(__file__).resolve().parents[3]


def r(step, parent=None, kind="decision", **kw):
    return {"run_id": "x", "step_id": step, "parent_step": parent, "agent": "a", "kind": kind,
            "ts": f"2026-12-02T00:00:{step:02d}+00:00", **kw}


def test_orphans_become_roots():
    tree = run_tree([r(5, parent=99), r(6, parent=5)])
    assert [n["step_id"] for n in tree] == [5]
    assert tree[0]["children"][0]["step_id"] == 6


def test_psi_zero_for_same_distribution_and_none_for_empty():
    a = ["GO"] * 10 + ["PIVOT"] * 10
    assert psi(a, list(a)) == 0
    assert psi([], a) is None
    assert psi(["GO"] * 20, ["NO-GO"] * 20) > 1


def test_cassette_keeps_only_model_and_tool_outputs_in_step_order():
    recs = [r(2, kind="tool_call", tool="search_kb", output=[1]), r(0),
            r(1, kind="llm_call", model="m", output='{"score": 3}')]
    c = cassette("x", recs)
    assert list(c["steps"]) == ["1", "2"]
    assert c["steps"]["1"][0]["output"] == '{"score": 3}'


def test_replay_export_cli(tmp_path, monkeypatch):
    traces = tmp_path / "traces"
    traces.mkdir()
    from datetime import UTC, datetime
    day = datetime.now(UTC).date().isoformat()
    rec = r(1, kind="llm_call", output="ok", run_id="run_9")
    rec["ts"] = f"{day}T00:00:01+00:00"
    (traces / f"{day}.jsonl").write_text(json.dumps(rec) + "\n")
    monkeypatch.setenv("APP_DATABASE_URL", "postgresql://unused")
    monkeypatch.setenv("TRACES_DIR", str(traces))
    from agentops.config import get_settings
    get_settings.cache_clear()
    out = tmp_path / "c.json"
    assert replay_main(["run_9", "--export", str(out)]) == 0
    assert json.loads(out.read_text())["steps"]["1"][0]["output"] == "ok"
    assert replay_main(["missing", "--export", str(out)]) == 1
    get_settings.cache_clear()


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_check_registry_fails_on_in_place_edit(tmp_path):
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "rubrics").mkdir()
    (repo / "scripts" / "check_registry.py").write_text(
        (ROOT / "scripts" / "check_registry.py").read_text())
    rubric = repo / "rubrics" / "risk@v1.yaml"
    rubric.write_text("a: 1\n")
    _git(repo, "init", "-q", "-b", "dev")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    _git(repo, "update-ref", "refs/remotes/origin/dev", "HEAD")
    script = [sys.executable, str(repo / "scripts" / "check_registry.py"), "dev"]

    assert subprocess.run(script, cwd=repo).returncode == 0
    (repo / "rubrics" / "risk@v2.yaml").write_text("a: 2\n")  # new version: fine
    assert subprocess.run(script, cwd=repo).returncode == 0
    rubric.write_text("a: 3\n")  # edited in place: fails
    assert subprocess.run(script, cwd=repo).returncode == 1
    missing = [sys.executable, str(repo / "scripts" / "check_registry.py"), "main"]
    assert subprocess.run(missing, cwd=repo).returncode == 2  # unknown base never passes
