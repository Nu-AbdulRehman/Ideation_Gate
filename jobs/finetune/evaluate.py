"""Fine-tuning evaluation (G§6.3, CLAUDE.md §4): base vs fine-tuned vs hosted model on the
hand-checked test set, one table.

  python evaluate.py --test data/test.jsonl \
      --model base=ollama:qwen2.5:1.5b-instruct \
      --model finetuned=ollama:scorer-lora \
      --model hosted=m5:openai/gpt-oss-120b --m5-url http://localhost:18084 \
      --out runs/eval-2026-12-06

Each model gets exactly the prompt the scorer serves (`prompt.build_messages` with the rubric
anchors, and never the gold label) and must answer with the JSON the validator accepts.
Columns: mean absolute error on the rows where human and model both scored, share within 1
point, valid-JSON rate (the raw answer, before any repair; `usable` is the rate after the
validator's repairs), share of cited ids that exist, abstention agreement, latency and cost per
score, and `errors` (calls that got no answer: timeouts, rate limits, an unreachable model).
Error rows are left out of every rate. No model gets a decoder constraint the others lack: the
evidence ids are not limited to an enum for any of them. The worst misses are listed: one of
them is the "fine-tuning did not help" case.
Hosted models are reached through M5 `/llm` (the key stays in the tools pod, CLAUDE.md §1.7).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from label_with_ollama import check, schema
from prompt import anchors_for, build_messages

Row = dict[str, Any]
# (messages, json schema) -> (raw answer, cost in USD)
Ask = Callable[[list[dict[str, str]], dict[str, Any]], tuple[str, float]]


def eval_schema() -> dict[str, Any]:
    """One output schema for every model. `label_with_ollama.schema` limits ids to the row's
    own with an enum, which would make "real ids" true by construction for Ollama only."""
    s = schema(["x"])
    s["properties"]["evidence_ids"]["items"] = {"type": "string"}
    return s


def read_jsonl(path: Path) -> list[Row]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def ollama_ask(url: str, model: str, timeout: float = 180.0) -> Ask:
    import httpx

    client = httpx.Client(base_url=url.rstrip("/"), timeout=timeout)

    def ask(messages: list[dict[str, str]], fmt: dict[str, Any]) -> tuple[str, float]:
        resp = client.post("/api/chat", json={
            "model": model, "messages": messages, "format": fmt, "stream": False,
            "keep_alive": "10m", "options": {"temperature": 0, "seed": 42, "num_ctx": 8192}})
        resp.raise_for_status()
        return str(resp.json()["message"]["content"]), 0.0

    return ask


def m5_ask(url: str, model: str, timeout: float = 120.0,
           transport: Any = None) -> Ask:
    import httpx

    client = httpx.Client(base_url=url.rstrip("/"), timeout=timeout, transport=transport)

    def ask(messages: list[dict[str, str]], fmt: dict[str, Any]) -> tuple[str, float]:
        resp = client.post("/llm", json={
            "role": "scorer", "model": model, "messages": messages, "temperature": 0,
            "max_tokens": 600, "response_format": {"type": "json_object"}, "fallback": False})
        resp.raise_for_status()
        body = resp.json()
        return str(body["content"]), float(body.get("cost_usd", 0.0))

    return ask


def evaluate_model(rows: list[Row], ask: Ask) -> dict[str, Any]:
    """Run every test row through one model; per-row details plus the summary numbers."""
    details: list[Row] = []
    schema_for_all = eval_schema()
    for row in rows:
        ids = [e["id"] for e in row["evidence"]]
        # The gold label must never reach a model: with "label" present, build_messages would
        # append it as the assistant's answer (CLAUDE.md §1.13, §1.14).
        shown = {k: v for k, v in row.items() if k != "label"}
        msgs = build_messages(shown, anchors=anchors_for(row["rubric_version"]))
        started = time.perf_counter()
        error = None
        try:
            raw, cost = ask(msgs, schema_for_all)
        except Exception as exc:  # a model that can't be reached is an error row, not a crash
            raw, cost, error = "", 0.0, type(exc).__name__
        seconds = time.perf_counter() - started
        out: Row = {"idea_id": row["idea_id"], "dimension": row["dimension"],
                    "human": row["label"]["score"], "seconds": seconds, "cost": cost,
                    "valid": False, "strict": False, "fixes": [], "model_score": None,
                    "ids_total": 0, "ids_real": 0, "error": error}
        if error is None:
            try:
                parsed = json.loads(raw)
                cited = [i for i in (parsed.get("evidence_ids") or []) if isinstance(i, str)]
                out["ids_total"], out["ids_real"] = len(cited), sum(i in ids for i in cited)
                label, fixes = check(raw, ids)
                out["valid"], out["model_score"] = True, label["score"]
                out["fixes"], out["strict"] = fixes, not fixes
                out["reason"] = label["reason"]
            except (ValueError, TypeError, AttributeError, OverflowError):
                pass
        details.append(out)
    return {"details": details, "summary": summarise(details)}


def summarise(details: list[Row]) -> dict[str, Any]:
    n = len(details)
    answered = [d for d in details if d["error"] is None]
    na = len(answered)
    both = [d for d in answered if d["valid"] and d["human"] is not None
            and d["model_score"] is not None]
    errs = [abs(d["human"] - d["model_score"]) for d in both]
    ids_total = sum(d["ids_total"] for d in answered)
    agree = [d for d in answered
             if d["valid"] and (d["human"] is None) == (d["model_score"] is None)]
    return {
        "n": n,
        "errors": n - na,
        "valid_json": round(sum(d["strict"] for d in answered) / na, 3) if na else None,
        "usable": round(sum(d["valid"] for d in answered) / na, 3) if na else None,
        "mae": round(statistics.fmean(errs), 3) if errs else None,
        "within_1": round(sum(e <= 1 for e in errs) / len(errs), 3) if errs else None,
        "n_scored_both": len(errs),
        "real_ids": (round(sum(d["ids_real"] for d in answered) / ids_total, 3)
                     if ids_total else None),
        "abstain_agreement": round(len(agree) / na, 3) if na else None,
        "latency_s": round(statistics.fmean(d["seconds"] for d in answered), 2) if na else None,
        "cost_per_score_usd": (round(statistics.fmean(d["cost"] for d in answered), 6)
                               if na else None),
    }


def worst_misses(details: list[Row], k: int = 5) -> list[Row]:
    scored = [d for d in details if d["valid"] and d["human"] is not None
              and d["model_score"] is not None]
    return sorted(scored, key=lambda d: -abs(d["human"] - d["model_score"]))[:k]


def markdown(results: dict[str, dict[str, Any]]) -> str:
    cols = [("mae", "MAE"), ("within_1", "within 1"), ("valid_json", "valid JSON"),
            ("usable", "usable"), ("errors", "errors"), ("real_ids", "real ids"),
            ("abstain_agreement", "abstain agree"),
            ("latency_s", "latency s"), ("cost_per_score_usd", "$/score")]
    out = ["| model | n | " + " | ".join(c for _, c in cols) + " |",
           "|---|---|" + "---|" * len(cols)]
    for name, r in results.items():
        s = r["summary"]
        cells = ["—" if s[k] is None else str(s[k]) for k, _ in cols]
        out.append(f"| {name} | {s['n']} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def make_ask(spec: str, ollama_url: str, m5_url: str | None) -> Ask:
    kind, _, name = spec.partition(":")
    if kind == "ollama":
        return ollama_ask(ollama_url, name)
    if kind == "m5":
        if not m5_url:
            raise SystemExit("m5:<model> needs --m5-url (port-forward svc/tools)")
        return m5_ask(m5_url, name)
    raise SystemExit(f"model spec must be ollama:<name> or m5:<model>, got {spec!r}")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", type=Path, required=True, help="data/test.jsonl from split.py")
    ap.add_argument("--model", action="append", required=True, metavar="NAME=SPEC")
    ap.add_argument("--ollama-url", default="http://localhost:11434")
    ap.add_argument("--m5-url")
    ap.add_argument("--out", type=Path, required=True, help="folder for results.json / table.md")
    ap.add_argument("--train", type=Path,
                    help="data/train.jsonl: fail if it shares any idea with the test rows")
    ap.add_argument("--limit", type=int, default=0, help="first N rows only (a trial run)")
    a = ap.parse_args(argv)
    rows = read_jsonl(a.test)
    if a.limit:
        rows = rows[: a.limit]
    if not rows or any(not r.get("checked_by") for r in rows):
        raise SystemExit("every test row must be hand-checked (checked_by set): G§6.1")
    if a.train:
        shared = {r["idea_id"] for r in rows} & {r["idea_id"] for r in read_jsonl(a.train)}
        if shared:
            raise SystemExit(f"{len(shared)} test ideas are also in {a.train}: "
                             f"{sorted(shared)[:5]}; re-run split.py (CLAUDE.md §1.14)")
    results: dict[str, dict[str, Any]] = {}
    for item in a.model:
        name, _, spec = item.partition("=")
        print(f"evaluating {name} ({spec}) on {len(rows)} rows", file=sys.stderr)
        results[name] = evaluate_model(rows, make_ask(spec, a.ollama_url, a.m5_url))
        results[name]["spec"] = spec
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "results.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    table = markdown(results)
    misses = {name: worst_misses(r["details"]) for name, r in results.items()}
    lines = [table, "", "Worst misses (model score vs human score):"]
    for name, ms in misses.items():
        lines.append(f"- {name}: " + "; ".join(
            f"{m['idea_id']}/{m['dimension']} human {m['human']} model {m['model_score']}"
            for m in ms))
    (a.out / "table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
