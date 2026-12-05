"""Draft labels for the M10t dataset with Qwen2.5 14B on Ollama (M10t design §2).

Resume-safe: every finished row is appended and flushed at once, and rows already in --out
are skipped, so the run can be stopped and restarted at any time.

Each label is checked in code before it is written (CLAUDE.md §1.4):
- Ollama's JSON-schema output limits `evidence_ids` to the row's own ids;
- the score is rounded to a 0.5 step inside 0–5;
- a score with no evidence ids becomes an abstention (score null), and the fix is recorded.
An invalid answer is retried once, with the validator's error added as a user turn (a resend
at temperature 0 would fail the same way). A row that fails twice goes to --errors, not into
the dataset. Transport failures (timeout, HTTP error, malformed body) are not written anywhere,
so a rerun retries those rows; 5 in a row stop the run.

Each row is labelled with the rubric its `rubric_version` names and the versioned labeller
prompt (prompts/labeller@v<N>.yaml); both versions are stored on the row (CLAUDE.md §1.12).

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

REPO = Path(__file__).resolve().parents[2]
RUBRICS = REPO / "rubrics"
LABELLER_PROMPT = REPO / "prompts" / "labeller@v1.yaml"
MAX_TRANSPORT_FAILURES = 5

Chat = Callable[[list[dict[str, str]], dict[str, Any]], str]


class ChatError(RuntimeError):
    """The model could not be reached or sent a malformed body: not the row's fault."""


def load_rubrics(folder: Path) -> dict[str, dict[str, Any]]:
    """Every rubric file, keyed by its id (`<dimension>@v<N>`), the value of `rubric_version`."""
    out = {}
    for f in sorted(folder.glob("*@v*.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8"))
        out[doc["id"]] = doc
    return out


def load_prompt(path: Path) -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("id", "note", "example_levels", "retry_note"):
        if key not in doc:
            raise ValueError(f"{path.name}: missing {key!r}")
    return doc


def worked_examples(rubric: dict[str, Any], levels: tuple[Any, ...] | list[Any]) -> str:
    """A few of the rubric's worked examples, for the labeller only (not the student model)."""
    parts = []
    for ex in rubric.get("examples", []):
        if ex["level"] in levels:
            inp, exp = ex["input"], ex["expected"]
            ev = "\n".join(f"[{e['id']}] ({e['source']}) {e['quote']}" for e in inp["evidence"])
            parts.append(
                f"Example (level {ex['level']}):\nIDEA: {inp['idea']}\n"
                f"FEATURES: {json.dumps(inp.get('features', {}), sort_keys=True)}\n"
                f"EVIDENCE:\n{ev or '(none)'}\nANSWER: {json.dumps(exp)}"
            )
    return "\n\n".join(parts)


def schema(evidence_ids: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "score": {"type": ["number", "null"]},
            "confidence": {"type": "number"},
            "evidence_ids": {
                "type": "array",
                "items": {"type": "string", "enum": evidence_ids or ["none"]},
            },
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
    label = {
        "score": score,
        "confidence": round(min(1.0, max(0.0, float(conf))), 2),
        "evidence_ids": kept,
        "reason": reason[:300],
    }
    return label, fixes


def label_row(
    row: dict[str, Any], rubric: dict[str, Any], chat: Chat, prompt: dict[str, Any]
) -> dict[str, Any]:
    """Raises ValueError when the answer is unusable twice; ChatError propagates."""
    msgs = build_messages(row, anchors=rubric_text(rubric))
    examples = worked_examples(rubric, prompt["example_levels"])
    msgs[0]["content"] += f"\n\n{prompt['note']}\n\n{examples}"
    ids = [e["id"] for e in row["evidence"]]
    last = ""
    for _attempt in range(2):
        raw = chat(msgs, schema(ids))
        try:
            label, fixes = check(raw, ids)
        except (ValueError, TypeError) as exc:  # JSONDecodeError is a ValueError
            last = f"{type(exc).__name__}: {exc}"
            # Retry with the error in the conversation: the same request at temperature 0
            # would give the same answer (review of #26).
            msgs = [
                *msgs,
                {"role": "assistant", "content": raw[:2000]},
                {"role": "user", "content": prompt["retry_note"].format(error=last)},
            ]
            continue
        return {
            **row,
            "label": label,
            "label_fixes": fixes,
            "labeller_prompt_version": prompt["id"],
        }
    raise ValueError(last)


def ollama_chat(url: str, model: str, timeout: float, transport: Any = None) -> Chat:
    """`transport` is for tests (httpx.MockTransport)."""
    import httpx  # only the real run needs it

    client = httpx.Client(base_url=url.rstrip("/"), timeout=timeout, transport=transport)

    def chat(messages: list[dict[str, str]], fmt: dict[str, Any]) -> str:
        try:
            resp = client.post(
                "/api/chat",
                json={
                    "model": model,
                    "messages": messages,
                    "format": fmt,
                    "stream": False,
                    "keep_alive": "30m",
                    "options": {"temperature": 0, "seed": 42, "num_ctx": 8192},
                },
            )
            resp.raise_for_status()
            content = resp.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise ChatError(f"{type(exc).__name__}: {exc}") from exc
        if not isinstance(content, str):
            raise ChatError("message.content is not a string")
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


def run(
    rows: list[dict[str, Any]],
    rubrics: dict[str, dict[str, Any]],
    chat: Chat,
    out: Path,
    errors: Path,
    source: str,
    prompt: dict[str, Any],
    log: Callable[[str], None] = print,
) -> int:
    """Label every row not yet in `out` or `errors`. Raises ChatError after
    MAX_TRANSPORT_FAILURES transport failures in a row (the model is down: stop, rerun later)."""
    done = done_keys(out) | done_keys(errors)
    todo = [r for r in rows if (r["idea_id"], r["dimension"]) not in done]
    log(f"{len(done)} already done, {len(todo)} to label")
    n = down = 0
    with out.open("a", encoding="utf-8") as fo, errors.open("a", encoding="utf-8") as fe:
        for i, row in enumerate(todo, 1):
            start = time.perf_counter()
            rubric = rubrics.get(row["rubric_version"])
            try:
                if rubric is None:
                    raise ValueError(f"no rubric file for {row['rubric_version']!r}")
                res = label_row(row, rubric, chat, prompt)
            except ChatError as exc:  # not written: a rerun retries the row
                down += 1
                log(f"{row['idea_id']}: model unreachable ({exc})")
                if down >= MAX_TRANSPORT_FAILURES:
                    raise
                continue
            except ValueError as exc:
                fe.write(json.dumps({**row, "error": str(exc)}, ensure_ascii=False) + "\n")
                fe.flush()
                down = 0
                continue
            down = 0
            res.update(
                label_source=source,
                label_ms=round((time.perf_counter() - start) * 1000),
                checked_by=None,
            )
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
    p.add_argument(
        "--prompt",
        type=Path,
        default=LABELLER_PROMPT,
        help="versioned labeller prompt (prompts/labeller@v<N>.yaml)",
    )
    a = p.parse_args(argv)
    rows = [json.loads(x) for x in a.inp.read_text(encoding="utf-8").splitlines() if x.strip()]
    errors = a.errors or a.out.with_suffix(".errors.jsonl")
    try:
        n = run(
            rows,
            load_rubrics(RUBRICS),
            ollama_chat(a.ollama_url, a.model, a.timeout),
            a.out,
            errors,
            f"ollama:{a.model}",
            load_prompt(a.prompt),
        )
    except ChatError as exc:
        print(
            f"stopped: {MAX_TRANSPORT_FAILURES} transport failures in a row ({exc}); "
            "rerun to continue",
            file=sys.stderr,
        )
        return 2
    print(json.dumps({"labelled_now": n, "out": str(a.out), "errors": str(errors)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
