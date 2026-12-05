"""python -m ingestion migrate | run | export --out FILE | seed --from FILE

run:    unprocessed raw items → cards, chunks, embeddings; then asks M7 to rebuild niches and
        M13 for a drift report (failures there are logged, never fatal).
export: snapshot of raw_items (G§5) as gzipped JSON lines; cards are rebuilt from it.
seed:   load a snapshot into an empty kb, then run."""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

import httpx
import psycopg

from common.logs import setup_logging
from common.migrate import apply
from ingestion.config import get_settings
from ingestion.pipeline import load_raw_items, run

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"
log = logging.getLogger("ingestion")


def _notify(url: str | None, path: str) -> None:
    if not url:
        return
    try:
        httpx.post(url.rstrip("/") + path, timeout=10.0).raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("notify failed", extra={"fields": {"path": path, "error": type(exc).__name__}})


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="ingestion")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser("run")
    ex = sub.add_parser("export")
    ex.add_argument("--out", required=True, type=Path)
    sd = sub.add_parser("seed")
    sd.add_argument("--from", dest="src", required=True, type=Path)
    a = p.parse_args(argv)
    s = get_settings()
    setup_logging("ingestion", s.log_level)

    if a.cmd == "migrate":
        print(json.dumps({"applied": apply(s.kb_database_url, MIGRATIONS)}))
        return 0
    if a.cmd == "export":
        with (psycopg.connect(s.kb_database_url) as conn,
              gzip.open(a.out, "wt", encoding="utf-8") as f):
            rows = conn.execute(
                "SELECT source, external_id, kind, url, payload, fetched_at FROM raw_items "
                "ORDER BY source, external_id")
            n = 0
            for src, ext, kind, url, payload, fetched in rows:
                f.write(json.dumps({"source": src, "external_id": ext, "kind": kind, "url": url,
                                    "payload": payload, "fetched_at": fetched.isoformat()}) + "\n")
                n += 1
        print(json.dumps({"exported": n, "out": str(a.out)}))
        return 0

    from ingestion.embed import FastEmbedder

    if a.cmd == "seed":
        with gzip.open(a.src, "rt", encoding="utf-8") as f:
            loaded = load_raw_items(s.kb_database_url, [json.loads(line) for line in f])
        log.info("seed loaded", extra={"fields": {"raw_items": loaded}})
    summary = run(s.kb_database_url, FastEmbedder(s.embed_model, s.model_cache), s.batch_size,
                  kind="seed" if a.cmd == "seed" else "ingest")
    print(json.dumps(asdict(summary)))
    if summary.added or summary.merged:
        _notify(s.analyst_url, "/rebuild")
        _notify(s.agentops_url, "/drift")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
