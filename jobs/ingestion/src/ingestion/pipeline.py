"""raw_items → cards → chunks → embeddings → kb (M6i design §2). Repeatable: a processed
raw item is never read again, a card id is a hash of its canonical URL, and a second card
for the same product merges into the first instead of duplicating it."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import psycopg
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from ingestion.normalise import canonical_url, normalise

log = logging.getLogger("ingestion")

CHUNK_CHARS = 1200   # ≈ 300 tokens
OVERLAP_CHARS = 200  # ≈ 50 tokens
MAX_CHUNKS = 8       # per card; long READMEs/issue bodies stop here
NEAR_DUP = 0.95      # cosine; plus the same name (M6i design §2 step 4)


class Embedder(Protocol):
    def __call__(self, texts: list[str]) -> list[list[float]]: ...


def chunk_texts(card: dict[str, Any]) -> list[str]:
    """Every chunk starts with the card name (and summary when it differs), so a chunk alone
    still says what it is about; the body is split on whitespace with overlap."""
    name, summary = card["name"], card.get("summary", "")
    head = name if not summary or summary.lower() in name.lower() else f"{name}. {summary}"
    body_parts = [card.get("problem", "")] if card.get("is_complaint") else []
    body_parts.append(card.get("text", ""))
    body = " ".join(" ".join(p.split()) for p in body_parts if p).strip()
    if body.lower().startswith(name.lower()):
        body = body[len(name):].lstrip(" .?:-")
    if not body or body.lower() in head.lower():
        return [head]
    out: list[str] = []
    i = 0
    while len(out) < MAX_CHUNKS:
        piece = body[i:i + CHUNK_CHARS]
        last = i + CHUNK_CHARS >= len(body)
        if not last and " " in piece:
            piece = piece[:piece.rfind(" ")]
        out.append(f"{head}\n{piece}")
        if last:  # the rest of the body fit in this chunk: stop, don't re-chunk the tail
            break
        i += max(len(piece) - OVERLAP_CHARS, 1)
    return out


def vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


def mean(vectors: list[list[float]]) -> list[float]:
    n = len(vectors)
    m = [sum(col) / n for col in zip(*vectors, strict=True)]
    norm = sum(x * x for x in m) ** 0.5 or 1.0
    return [x / norm for x in m]


@dataclass
class Summary:
    run_id: str
    added: int = 0
    merged: int = 0
    dropped: int = 0
    errors: int = 0
    by_source: dict[str, int] = field(default_factory=dict)


def _merge_source(cur: psycopg.Cursor[Any], card_id: str, source: str, url: str) -> None:
    cur.execute(
        "INSERT INTO card_sources (card_id, platform, url, fetched_at) VALUES (%s, %s, %s, now()) "
        "ON CONFLICT DO NOTHING", (card_id, source, url))


def _insert_card(cur: psycopg.Cursor[Any], card: dict[str, Any], raw_key: str,
                 chunks: list[str], embs: list[list[float]]) -> None:
    cur.execute(
        """INSERT INTO cards (id, name, summary, problem, customer, niche_tags, stage, source,
               url, published_at, fetched_at, text, is_product, is_complaint, external_key,
               embedding)
           VALUES (%(id)s, %(name)s, %(summary)s, %(problem)s, %(customer)s, %(niche_tags)s,
               %(stage)s, %(source)s, %(url)s, %(published_at)s, %(fetched_at)s, %(text)s,
               %(is_product)s, %(is_complaint)s, %(external_key)s, %(embedding)s::vector)""",
        {**card, "niche_tags": card.get("niche_tags", []), "stage": card.get("stage", "unknown"),
         "is_product": card.get("is_product", False),
         "is_complaint": card.get("is_complaint", False),
         "url": canonical_url(card["url"]), "external_key": raw_key, "embedding": vec(mean(embs))},
    )
    for n, (text, emb) in enumerate(zip(chunks, embs, strict=True)):
        cur.execute(
            "INSERT INTO chunks (chunk_id, card_id, ord, text, embedding, source, published_at, "
            "is_complaint) VALUES (%s, %s, %s, %s, %s::vector, %s, %s, %s)",
            (f"{card['id']}#c{n}", card["id"], n, text, vec(emb), card["source"],
             card["published_at"], card.get("is_complaint", False)),
        )
    _merge_source(cur, card["id"], card["source"], card["url"])
    if card.get("alt_url"):
        _merge_source(cur, card["id"], card["source"], card["alt_url"])


def process_batch(conn: psycopg.Connection[Any], embed: Embedder, limit: int,
                  summary: Summary) -> int:
    """Turn up to `limit` unprocessed raw items into cards in one transaction."""
    with conn.transaction(), conn.cursor() as cur:
        rows = cur.execute(
            "SELECT source, external_id, kind, url, payload, fetched_at FROM raw_items "
            "WHERE processed_at IS NULL ORDER BY fetched_at, source, external_id LIMIT %s "
            "FOR UPDATE SKIP LOCKED", (limit,)).fetchall()
        if not rows:
            return 0
        cards: list[tuple[str, dict[str, Any], list[str]]] = []
        for source, ext, kind, url, payload, fetched_at in rows:
            try:
                card = normalise(source, kind, url, payload, fetched_at)
            except ValidationError:
                card = None
            if card is None:
                summary.dropped += 1
                continue
            cards.append((f"{source}:{ext}", card, chunk_texts(card)))
        flat = [t for _, _, chunks in cards for t in chunks]
        vectors = embed(flat) if flat else []
        pos = 0
        for raw_key, card, chunks in cards:
            embs = vectors[pos:pos + len(chunks)]
            pos += len(chunks)
            if cur.execute("SELECT 1 FROM cards WHERE id = %s", (card["id"],)).fetchone():
                _merge_source(cur, card["id"], card["source"], card["url"])
                summary.merged += 1
                continue
            dup = cur.execute(
                "SELECT id FROM cards WHERE lower(name) = lower(%s) "
                "AND 1 - (embedding <=> %s::vector) >= %s LIMIT 1",
                (card["name"], vec(mean(embs)), NEAR_DUP)).fetchone()
            if dup:
                _merge_source(cur, dup[0], card["source"], card["url"])
                summary.merged += 1
                continue
            _insert_card(cur, card, raw_key, chunks, embs)
            summary.added += 1
            summary.by_source[card["source"]] = summary.by_source.get(card["source"], 0) + 1
        cur.execute("UPDATE raw_items SET processed_at = now() WHERE (source, external_id) IN "
                    "(SELECT unnest(%s::text[]), unnest(%s::text[]))",
                    ([r[0] for r in rows], [r[1] for r in rows]))
    return len(rows)


def run(dsn: str, embed: Embedder, batch_size: int = 500, kind: str = "ingest") -> Summary:
    summary = Summary(run_id=f"{kind}-{uuid.uuid4().hex[:10]}")
    with psycopg.connect(dsn) as conn:
        conn.execute("INSERT INTO ingestion_runs (run_id, kind) VALUES (%s, %s)",
                     (summary.run_id, kind))
        conn.commit()
        error = None
        try:
            while process_batch(conn, embed, batch_size, summary):
                log.info("batch", extra={"fields": {"added": summary.added,
                                                    "merged": summary.merged}})
        except Exception as exc:  # recorded on the run row, then re-raised for the Job status
            error = f"{type(exc).__name__}: {exc}"[:500]
            summary.errors += 1
            raise
        finally:
            conn.rollback()
            if summary.added or summary.merged:
                conn.execute("UPDATE kb_meta SET value = (value::int + 1)::text "
                             "WHERE key = 'index_ver'")
            conn.execute(
                "UPDATE ingestion_runs SET added=%s, merged=%s, dropped=%s, errors=%s, error=%s, "
                "finished_at=%s WHERE run_id=%s",
                (summary.added, summary.merged, summary.dropped, summary.errors, error,
                 datetime.now(UTC), summary.run_id))
            conn.commit()
    return summary


def load_raw_items(dsn: str, rows: list[dict[str, Any]]) -> int:
    """Seed: insert snapshot raw items (idempotent); `run` then rebuilds cards from them."""
    added = 0
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        for r in rows:
            cur.execute(
                "INSERT INTO raw_items (source, external_id, kind, url, payload, fetched_at) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (r["source"], r["external_id"], r["kind"], r["url"], Jsonb(r["payload"]),
                 r["fetched_at"]))
            added += cur.rowcount
    return added
