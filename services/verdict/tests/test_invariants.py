"""Determinism, purity (no model or network imports) and property tests."""

import ast
import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from tests.conftest import make_input, worked_input
from verdict.engine import VerdictConfig, evaluate, load_config
from verdict.schemas import DIMENSIONS

PKG = Path(__file__).resolve().parents[1] / "src" / "verdict"
FORBIDDEN = {
    "httpx",
    "requests",
    "aiohttp",
    "urllib3",
    "socket",
    "openai",
    "anthropic",
    "groq",
    "ollama",
    "torch",
    "transformers",
    "peft",
    "trl",
    "llama_cpp",
    "langchain",
    "litellm",
}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def test_engine_imports_only_stdlib_pydantic_yaml() -> None:
    allowed = set(sys.stdlib_module_names) | {"pydantic", "yaml", "verdict"}
    for f in (PKG / "engine").glob("*.py"):
        extra = _imports(f) - allowed
        assert not extra, f"{f.name} imports {extra}"


def test_no_model_or_network_client_anywhere_in_the_service() -> None:
    for f in PKG.rglob("*.py"):
        bad = _imports(f) & FORBIDDEN
        assert not bad, f"{f.relative_to(PKG)} imports {bad} (CLAUDE.md §1.3)"


def test_purity_check_catches_a_model_import(tmp_path: Path) -> None:
    f = tmp_path / "x.py"
    f.write_text("import ollama\nfrom openai import OpenAI\n")
    assert _imports(f) & FORBIDDEN == {"ollama", "openai"}


def test_same_input_gives_byte_identical_output(cfg: VerdictConfig) -> None:
    a = evaluate(worked_input(), cfg).model_dump_json()
    b = evaluate(
        worked_input(), load_config(Path(__file__).resolve().parents[3] / "config" / "verdict.yaml")
    ).model_dump_json()
    assert a == b


score = st.one_of(st.none(), st.decimals(0, 5, places=2).map(float))
conf = st.decimals(0, 1, places=2).map(float)


@settings(max_examples=150, deadline=None)
@given(
    scores=st.fixed_dictionaries({d: score for d in DIMENSIONS}),
    confs=st.fixed_dictionaries({d: conf for d in DIMENSIONS}),
    goal=st.sampled_from(["startup", "portfolio", "course_project"]),
    n_sources=st.integers(0, 12),
    n_platforms=st.integers(0, 5),
    effort=st.integers(0, 400),
)
def test_properties(scores, confs, goal, n_sources, n_platforms, effort) -> None:  # type: ignore[no-untyped-def]
    cfg = load_config(Path(__file__).resolve().parents[3] / "config" / "verdict.yaml")
    inp = make_input(
        scores,
        conf=confs,
        goal=goal,
        n_sources=n_sources,
        n_platforms=n_platforms,
        effort_hours=effort,
        available_hours=200,
    )
    v = evaluate(inp, cfg)
    assert v.verdict in {"GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"}
    assert v.score is None or 0 <= v.score <= 100
    assert 0 <= v.confidence <= 1
    if n_sources < 3 or n_platforms < 2:
        assert v.verdict == "INSUFFICIENT_EVIDENCE"
    if v.verdict == "GO":
        assert (
            v.score is not None and v.score >= 70 and not v.floor_breaches and v.confidence >= 0.5
        )
    if v.stability is not None:
        assert v.sensitivity.runs == 14
    assert v.model_dump_json() == evaluate(inp, cfg).model_dump_json()
