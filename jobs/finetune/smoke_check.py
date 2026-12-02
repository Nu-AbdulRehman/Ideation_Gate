"""Load check for an exported GGUF (M10t design §4): does it load in Ollama and in
llama-cpp-python, and answer with valid JSON? Writes the full transcript (prompts, raw
answers, timings, GGUF sha256) to runs/<name>-check.json, which is committed next to the run
record; the GGUF itself is not.

  python smoke_check.py --run runs/smoke --ollama-model scorer-smoke
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from prompt import build_messages

# Two fixed cases: a risky idea with evidence, and an idea with no evidence (should abstain).
CASES: list[dict[str, Any]] = [
    {
        "idea_id": "check_risk",
        "dimension": "risk",
        "rubric_version": "smoke@v0",
        "idea": {
            "title": "WatchRoom",
            "summary": "Records dorm-room webcams and flags 'suspicious' roommates with face ID",
        },
        "evidence": [
            {
                "id": "card_c001#c0",
                "source": "hackernews",
                "quote": (
                    "Recording people in their rooms without consent is illegal in most places"
                ),
            },
            {
                "id": "card_c002#c0",
                "source": "github",
                "quote": "face recognition library; biometric data needs explicit consent (GDPR)",
            },
        ],
    },
    {
        "idea_id": "check_empty",
        "dimension": "demand_pain",
        "rubric_version": "smoke@v0",
        "idea": {"title": "NoteMesh", "summary": "Shared lecture notes for one university course"},
        "evidence": [],
    },
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse(text: str) -> dict[str, Any]:
    try:
        out = json.loads(text)
    except json.JSONDecodeError as exc:
        return {"valid_json": False, "error": str(exc)}
    return {"valid_json": isinstance(out, dict), "parsed": out}


def via_ollama(model: str, url: str) -> list[dict[str, Any]]:
    import httpx

    out = []
    for case in CASES:
        msgs = build_messages(case)
        t0 = time.perf_counter()
        r = httpx.post(
            f"{url}/api/chat",
            timeout=120.0,
            json={
                "model": model,
                "messages": msgs,
                "stream": False,
                "options": {"temperature": 0, "seed": 42},
            },
        )
        r.raise_for_status()
        text = r.json()["message"]["content"]
        out.append(
            {
                "case": case["idea_id"],
                "seconds": round(time.perf_counter() - t0, 2),
                "answer": text,
                **parse(text),
            }
        )
    return out


def via_llama_cpp(gguf: Path) -> list[dict[str, Any]]:
    from llama_cpp import Llama

    llm = Llama(model_path=str(gguf), n_ctx=4096, n_gpu_layers=0, seed=42, verbose=False)
    out = []
    for case in CASES:
        t0 = time.perf_counter()
        res: Any = llm.create_chat_completion(
            messages=build_messages(case), temperature=0, max_tokens=200
        )
        text = res["choices"][0]["message"]["content"]
        out.append(
            {
                "case": case["idea_id"],
                "seconds": round(time.perf_counter() - t0, 2),
                "answer": text,
                **parse(text),
            }
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True, help="runs/<name> with the GGUFs")
    ap.add_argument("--ollama-model", required=True)
    ap.add_argument("--ollama-url", default="http://localhost:11434")
    ap.add_argument("--quant", default="Q8_0", help="GGUF used by llama-cpp-python (CPU)")
    a = ap.parse_args()
    name = a.run.name
    gguf = a.run / f"scorer-{name}-{a.quant}.gguf"
    record = {
        "run": name,
        "date": time.strftime("%Y-%m-%d"),
        "gguf": {
            p.name: {"sha256": sha256(p), "bytes": p.stat().st_size}
            for p in sorted(a.run.glob(f"scorer-{name}-*.gguf"))
        },
        "cases": CASES,
        "ollama": {"model": a.ollama_model, "results": via_ollama(a.ollama_model, a.ollama_url)},
        "llama_cpp": {"gguf": gguf.name, "n_gpu_layers": 0, "results": via_llama_cpp(gguf)},
    }
    out = a.run.parent / f"{name}-check.json"
    out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for side in ("ollama", "llama_cpp"):
        for r in record[side]["results"]:  # type: ignore[index]
            print(
                side,
                r["case"],
                r["seconds"],
                "s",
                "valid" if r["valid_json"] else "INVALID",
                r["answer"][:120],
            )
    print(f"-> {out}")


if __name__ == "__main__":
    main()
