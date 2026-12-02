"""Draft labels for the M10t dataset with Qwen2.5 14B on Ollama (M10t design §2).

Resume-safe: every finished row is appended and flushed at once, and rows already in --out
are skipped, so the run can be stopped and restarted at any time.

Each label is checked in code before it is written (CLAUDE.md §1.4):
- Ollama's JSON-schema output limits `evidence_ids` to the row's own ids;
- the score is rounded to a 0.5 step inside 0–5;
- a score with no evidence ids becomes an abstention (score null), and the fix is recorded.
A row whose answer still fails after one retry goes to --errors, not into the dataset.

Usage:
  python label_with_ollama.py --model qwen2.5:14b-instruct-q4_K_M \
      --in data/raw.jsonl --out data/labelled.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from prompt import build_messages, rubric_text

RUBRICS = Path(__file__).resolve().parents[2] / "rubrics"
LABELLER_NOTE = (
    "You are labelling training data for a small scoring model. Read the anchors carefully, "
    "pick the level whose description fits the evidence best, and cite every evidence id the "
    "score relies on. Evidence that is off-topic for the idea does not count; if none is "
    "on-topic, abstain."
)

Chat = Callable[[list[dict[str, str]], dict[str, Any]], str]


def load_rubrics(folder: Path, version: int = 1) -> dict[str, dict[str, Any]]:
    out = {}
    for f in sorted(folder.glob(f"*@v{version}.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8"))
        out[doc["dimension"]] = doc
    return out


def worked_examples(rubric: dict[str, Any], levels: tuple[Any, ...] = (5, 2, "abstain")) -> str:
    """A few of the rubric's worked examples, for the labeller only (not the student model)."""
    parts = []
    for ex in rubric.get("examples", []):
        if ex["level"] in levels:
            inp, exp = ex["input"], ex["expected"]
            ev = "\n".join(f"[{e['id']}] ({e['source']}) {e['quote']}" for e in inp["evidence"])
            parts.append(f"Example (level {ex['level']}):\nIDEA: {inp['idea']}\n"
                         f"FEATURES: {json.dumps(inp.get('features', {}), sort_keys=True)}\n"
                         f"EVIDENCE:\n{ev or '(none)'}\nANSWER: {json.dumps(exp)}")
    return "\n\n".join(parts)


def schema(evidence_ids: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "score": {"type": ["number", "null"]},
            "confidence": {"type": "number"},
            "evidence_ids": {"type": "array",
                             "items": {"type": "string", "enum": evidence_ids or ["none"]}},
            "reason": {"type": "string"},
        },
        "required": ["score", "confidence", "evidence_ids", "reason"],
    }


def check(raw: str, evidence_ids: list[str]) -> tuple[dict[str, Any], list[str]]:
    """Parse and repair a label. Raises ValueError/TypeError when it can't be used at all."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise TypeError("answer is not a JSON object")
    fixes: list[str] = []
    allowed = set(evidence_ids)
    ids = [i for i in dict.fromkeys(data.get("evidence_ids") or []) if isinstance(i, str)]
    kept = [i for i in ids if i in allowed]
    if len(kept) != len(ids):
        fixes.append("dropped_unknown_ids")
    score = data.get("score")
    if score is not None:
        if isinstance(score, bool) or not isinstance(score, int | float):
            raise TypeError(f"score is not a number: {score!r}")
        rounded = min(5.0, max(0.0, round(float(score) * 2) / 2))
        if rounded != score:
            fixes.append("rounded_score")
        score = rounded
    if score is not None and not kept:
        fixes.append("score_without_ids_to_abstain")
        score = None
    conf = data.get("confidence")
    if isinstance(conf, bool) or not isinstance(conf, int | float):
        raise TypeError(f"confidence is not a number: {conf!r}")
    reason = " ".join(str(data.get("reason") or "").split())
    if not reason:
        raise ValueError("empty reason")
    label = {"score": score, "confidence": round(min(1.0, max(0.0, float(conf))), 2),
             "evidence_ids": kept, "reason": reason[:300]}
    return label, fixes


def label_row(row: dict[str, Any], rubric: dict[str, Any], chat: Chat) -> dict[str, Any]:
    msgs = build_messages(row, anchors=rubric_text(rubric))
    msgs[0]["content"] += f"\n\n{LABELLER_NOTE}\n\n{worked_examples(rubric)}"
    ids = [e["id"] for e in row["evidence"]]
    last = ""
    for _attempt in range(2):
        raw = chat(msgs, schema(ids))
        try:
            label, fixes = check(raw, ids)
        except (ValueError, TypeError) as exc:  # JSONDecodeError is a ValueError
            last = f"{type(exc).__name__}: {exc}"
            continue
        return {**row, "label": label, "label_fixes": fixes}
    raise ValueError(last)


def ollama_chat(url: str, model: str, timeout: float) -> Chat:
    import httpx

    client = httpx.Client(base_url=url.rstrip("/"), timeout=timeout)

    def chat(messages: list[dict[str, str]], fmt: dict[str, Any]) -> str:
        resp = client.post("/api/chat", json={
            "model": model, "messages": messages, "format": fmt, "stream": False,
            "keep_alive": "30m", "options": {"temperature": 0, "seed": 42, "num_ctx": 8192},
        })
        resp.raise_for_status()
        content: str = resp.json()["message"]["content"]
        return content

    return chat


def done_keys(path: Path) -> set[tuple[str, str]]:
    if not path.exists():
        return set()
    keys = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            keys.add((r["idea_id"], r["dimension"]))
    return keys


def run(rows: list[dict[str, Any]], rubrics: dict[str, dict[str, Any]], chat: Chat,
        out: Path, errors: Path, source: str, log: Callable[[str], None] = print) -> int:
    done = done_keys(out) | done_keys(errors)
    todo = [r for r in rows if (r["idea_id"], r["dimension"]) not in done]
    log(f"{len(done)} already done, {len(todo)} to label")
    n = 0
    with out.open("a", encoding="utf-8") as fo, errors.open("a", encoding="utf-8") as fe:
        for i, row in enumerate(todo, 1):
            start = time.perf_counter()
            try:
                res = label_row(row, rubrics[row["dimension"]], chat)
            except ValueError as exc:
                fe.write(json.dumps({**row, "error": str(exc)}, ensure_ascii=False) + "\n")
                fe.flush()
                continue
            res.update(label_source=source, label_ms=round((time.perf_counter() - start) * 1000),
                       checked_by=None)
            fo.write(json.dumps(res, ensure_ascii=False) + "\n")
            fo.flush()
            n += 1
            if i % 10 == 0:
                log(f"{i}/{len(todo)} labelled")
    return n


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="label_with_ollama")
    p.add_argument("--model", default="qwen2.5:14b-instruct-q4_K_M")
    p.add_argument("--ollama-url", default="http://localhost:11434")
    p.add_argument("--in", dest="inp", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--errors", type=Path, help="default: <out>.errors.jsonl")
    p.add_argument("--timeout", type=float, default=180.0)
    a = p.parse_args(argv)
    rows = [json.loads(x) for x in a.inp.read_text(encoding="utf-8").splitlines() if x.strip()]
    errors = a.errors or a.out.with_suffix(".errors.jsonl")
    n = run(rows, load_rubrics(RUBRICS), ollama_chat(a.ollama_url, a.model, a.timeout),
            a.out, errors, f"ollama:{a.model}")
    print(json.dumps({"labelled_now": n, "out": str(a.out), "errors": str(errors)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
