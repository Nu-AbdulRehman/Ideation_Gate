from __future__ import annotations

from datetime import UTC, datetime

import psycopg
from conftest import fake_embed

from ingestion.normalise import canonical_url, card_id, normalise
from ingestion.pipeline import MAX_CHUNKS, chunk_texts, load_raw_items, run

NOW = datetime(2026, 12, 1, tzinfo=UTC)

SHOW = {"source": "hackernews", "external_id": "101", "kind": "launch",
        "url": "https://taskly.app/?utm_source=hn",
        "payload": {"title": "Show HN: Taskly – offline notes for students",
                    "story_text": "I built Taskly because exports were slow.",
                    "url": "https://taskly.app/?utm_source=hn",
                    "hn_url": "https://news.ycombinator.com/item?id=101", "points": 40,
                    "created_at": "2026-03-02T10:00:00Z"},
        "fetched_at": NOW.isoformat()}
PH_SAME = {"source": "producthunt", "external_id": "ph9", "kind": "launch",
           "url": "https://www.producthunt.com/posts/taskly",
           "payload": {"name": "Taskly", "tagline": "Offline notes for students",
                       "description": "Notes that work offline.",
                       "website": "https://www.taskly.app/", "topics": ["productivity"],
                       "created_at": "2026-03-05T10:00:00Z"},
           "fetched_at": NOW.isoformat()}
ASK = {"source": "hackernews", "external_id": "202", "kind": "pain",
       "url": "https://news.ycombinator.com/item?id=202",
       "payload": {"title": "Ask HN: Why is invoicing for freelancers still so painful?",
                   "story_text": "Every tool I try is built for agencies.\n\nSecond para.",
                   "hn_url": "https://news.ycombinator.com/item?id=202", "points": 12,
                   "created_at": "2026-04-01T10:00:00Z"},
       "fetched_at": NOW.isoformat()}
ISSUE = {"source": "github", "external_id": "issue:7", "kind": "feature_request",
         "url": "https://github.com/acme/notes/issues/7",
         "payload": {"title": "Export to Markdown", "body": "Please add markdown export." * 200,
                     "repo": "acme/notes", "created_at": "2026-05-01T00:00:00Z"},
         "fetched_at": NOW.isoformat()}


def _q(dsn: str, sql: str):
    with psycopg.connect(dsn) as c:
        return c.execute(sql).fetchall()


def test_canonical_url_and_stable_card_id():
    a = canonical_url("HTTPS://WWW.Taskly.app/path/?utm_source=x&b=2&a=1#top")
    assert a == "https://taskly.app/path?a=1&b=2"
    assert card_id("https://taskly.app/?ref=hn") == card_id("https://www.taskly.app")
    assert card_id("https://taskly.app").startswith("card_") and len(card_id("x")) == 17


def test_normalise_each_source():
    show = normalise(**{k: SHOW[k] for k in ("source", "kind", "url", "payload")}, fetched_at=NOW)
    assert show and show["name"] == "Taskly" and show["summary"] == "offline notes for students"
    assert show["is_product"] and show["customer"] == "students"
    ask = normalise("hackernews", "pain", ASK["url"], ASK["payload"], NOW)
    assert ask and ask["is_complaint"] and ask["problem"].startswith("Why is invoicing")
    assert ask["customer"] == "freelancers"
    gh = normalise("github", "feature_request", ISSUE["url"], ISSUE["payload"], NOW)
    assert gh and gh["customer"] == "users of acme/notes" and gh["is_complaint"]
    assert normalise("hackernews", "launch", "https://x.io/aa", {"title": ""}, NOW) is None


def test_unknown_customer_stays_empty_instead_of_guessing():
    card = normalise("github", "product", "https://github.com/a/b",
                     {"full_name": "a/b", "description": "A fast CLI"}, NOW)
    assert card and card["customer"] == ""


def test_chunks_keep_header_overlap_and_cap():
    card = normalise("github", "feature_request", ISSUE["url"], ISSUE["payload"], NOW)
    chunks = chunk_texts(card)
    assert 1 < len(chunks) <= MAX_CHUNKS
    assert all(c.startswith("Export to Markdown.") for c in chunks)
    body0, body1 = chunks[0].split("\n", 1)[1], chunks[1].split("\n", 1)[1]
    assert body0[-100:] in body1  # overlap


def test_ingest_cards_chunks_and_rerun_adds_nothing(dsn):
    load_raw_items(dsn, [SHOW, ASK, ISSUE])
    first = run(dsn, fake_embed)
    assert (first.added, first.merged, first.dropped) == (3, 0, 0)
    second = run(dsn, fake_embed)
    assert (second.added, second.merged) == (0, 0)
    assert load_raw_items(dsn, [SHOW, ASK, ISSUE]) == 0  # same raw items: nothing new
    assert _q(dsn, "SELECT count(*) FROM cards")[0][0] == 3
    orphans = _q(dsn, "SELECT count(*) FROM chunks c LEFT JOIN cards k ON k.id = c.card_id "
                      "WHERE k.id IS NULL OR c.chunk_id NOT LIKE c.card_id || '#c%'")
    assert orphans[0][0] == 0
    assert _q(dsn, "SELECT value FROM kb_meta WHERE key='index_ver'")[0][0] == "1"
    runs = _q(dsn, "SELECT kind, added, finished_at IS NOT NULL FROM ingestion_runs ORDER BY "
                   "started_at")
    assert runs == [("ingest", 3, True), ("ingest", 0, True)]


def test_same_product_from_two_sources_is_one_card(dsn):
    load_raw_items(dsn, [SHOW, PH_SAME])
    s = run(dsn, fake_embed)
    assert (s.added, s.merged) == (1, 1)
    platforms = {r[0] for r in _q(dsn, "SELECT platform FROM card_sources")}
    assert platforms == {"hackernews", "producthunt"}


def test_near_duplicate_with_same_name_merges(dsn):
    other = {**ASK, "external_id": "203", "url": "https://news.ycombinator.com/item?id=203",
             "payload": {**ASK["payload"], "hn_url": "https://news.ycombinator.com/item?id=203"}}
    load_raw_items(dsn, [ASK, other])
    s = run(dsn, fake_embed)
    assert (s.added, s.merged) == (1, 1)


def test_bad_item_is_dropped_not_fatal(dsn):
    bad = {**SHOW, "external_id": "999", "payload": {"title": "   "}}
    load_raw_items(dsn, [bad, ASK])
    s = run(dsn, fake_embed)
    assert (s.added, s.dropped) == (1, 1)
    assert _q(dsn, "SELECT count(*) FROM raw_items WHERE processed_at IS NULL")[0][0] == 0


def test_short_body_is_one_chunk():
    card = {"name": "Taskly", "summary": "offline notes", "text": "I built Taskly because exports "
            "were slow.", "problem": "", "is_complaint": False}
    assert chunk_texts(card) == ["Taskly. offline notes\nI built Taskly because exports were slow."]


def test_body_just_over_one_chunk_is_two_chunks():
    words = " ".join(f"w{i:04d}" for i in range(300))  # 1,799 chars
    chunks = chunk_texts({"name": "X", "summary": "", "text": words, "is_complaint": False})
    assert len(chunks) == 2
    assert chunks[1].endswith("w0299")


def test_question_title_not_repeated_in_head_or_body():
    ask = normalise("hackernews", "pain", ASK["url"], ASK["payload"], NOW)
    first = chunk_texts(ask)[0]
    assert first.count("Why is invoicing for freelancers still so painful") == 1
