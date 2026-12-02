from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from conftest import fixture, ok

from scouts.clients.tools import SourceError
from scouts.services.runner import run_source
from scouts.sources import github, hn

CFG = {"topics": ["devtools"], "producthunt_topics": ["saas"]}
HN_PATH = "hn.algolia.com/api/v1/search_by_date"


async def _rows(repo, sql):
    async with repo.pool.connection() as c:
        return await (await c.execute(sql)).fetchall()


def test_hn_pick_drops_unsettled_spam_and_author():
    hits = fixture("hn_show_page")["hits"]
    items = [i for h in hits if (i := hn.pick(h, "launch"))]
    assert [i.external_id for i in items] == ["50633531"]  # the 1-point posts are dropped
    assert "author" not in items[0].payload and items[0].kind == "launch"


def test_github_pick_skips_forks_and_pull_requests():
    repo = fixture("gh_repos_page")["items"][0]
    assert github.pick_repo({**repo, "fork": True}) is None
    issue = fixture("gh_issues_page")["items"][0]
    assert github.pick_issue({**issue, "pull_request": {}}) is None
    item = github.pick_issue(issue)
    assert item and item.kind == "feature_request" and "user" not in item.payload


async def test_hn_run_stores_items_and_second_run_adds_nothing(repo, fake_tools, tools):
    pages = (ok(fixture("hn_show_page")), ok(fixture("hn_ask_page")), ok({"hits": []}))
    fake_tools.on(HN_PATH, *pages)
    first = await run_source("hackernews", repo, tools(), CFG, max_pages=3)
    assert first.error is None and first.added == 3  # 1 show + 2 ask with >= 2 points
    pages = (ok(fixture("hn_show_page")), ok(fixture("hn_ask_page")), ok({"hits": []}))
    fake_tools.on(HN_PATH, *pages)
    second = await run_source("hackernews", repo, tools(), CFG, max_pages=3)
    assert second.added == 0
    kinds = sorted(r[0] for r in await _rows(repo, "SELECT kind FROM raw_items"))
    assert kinds == ["launch", "pain", "pain"]


async def test_cursor_saved_and_used_as_floor(repo, fake_tools, tools):
    fake_tools.on(HN_PATH, ok(fixture("hn_show_page")), ok({"hits": []}))
    await run_source("hackernews", repo, tools(), CFG, max_pages=2)
    cursor = await repo.get_cursor("hackernews")
    newest = max(h["created_at_i"] for h in fixture("hn_show_page")["hits"])
    assert cursor["show_hn"] == newest
    fake_tools.calls.clear()
    await run_source("hackernews", repo, tools(), CFG, max_pages=1)
    filters = fake_tools.calls[0]["params"]["numericFilters"]
    assert f"created_at_i>{newest}" in filters and "created_at_i<" in filters


async def test_page_cap_stops_pagination(repo, fake_tools, tools):
    full = {"hits": [{**fixture("hn_ask_page")["hits"][0], "objectID": str(i),
                      "created_at_i": 1_700_000_000 - i} for i in range(100)]}
    fake_tools.on(HN_PATH, ok(full))
    await run_source("hackernews", repo, tools(), CFG, max_pages=2)
    assert len(fake_tools.calls) == 4  # 2 pages x (show_hn, ask_hn), never more


async def test_429_backs_off_then_succeeds(repo, fake_tools, tools):
    limited = httpx.Response(429, headers={"retry-after": "3"}, json={"error": "rate_limited"})
    fake_tools.on("api.github.com/search/repositories", limited, ok(fixture("gh_repos_page")))
    fake_tools.on("api.github.com/search/issues", ok(fixture("gh_issues_page")))
    client = tools()
    result = await run_source("github", repo, client, CFG, max_pages=1)
    assert result.error is None and result.added == 3
    assert client.sleeps == [3.0]


async def test_failing_source_is_recorded_and_others_continue(repo, fake_tools, tools):
    fake_tools.on(HN_PATH, ok({"message": "down"}, status=503))
    fake_tools.on("api.github.com/search/repositories", ok(fixture("gh_repos_page")))
    bad = await run_source("hackernews", repo, tools(), CFG, max_pages=1)
    good = await run_source("github", repo, tools(), CFG, max_pages=1)
    assert bad.error and "503" in bad.error and good.error is None and good.added == 2
    runs = await _rows(repo, "SELECT source, errors, error IS NOT NULL FROM ingestion_runs "
                             "ORDER BY started_at")
    assert runs == [("hackernews", 1, True), ("github", 0, False)]
    assert await repo.get_cursor("hackernews") == {}  # a failed run never moves the cursor


async def test_empty_source_ends_cleanly(repo, fake_tools, tools):
    fake_tools.on(HN_PATH, ok({"hits": []}))
    r = await run_source("hackernews", repo, tools(), CFG, max_pages=5)
    assert (r.added, r.error) == (0, None) and len(fake_tools.calls) == 2


async def test_refusal_by_tools_is_not_retried(fake_tools, tools):
    fake_tools.on(HN_PATH, httpx.Response(403, json={"error": "robots_disallow"}))
    client = tools()
    with pytest.raises(SourceError, match="robots_disallow"):
        await client.fetch("https://hn.algolia.com/api/v1/search_by_date", "hackernews")
    assert client.sleeps == [] and len(fake_tools.calls) == 1


def test_sources_never_open_their_own_http_client():
    src = Path(__file__).parents[1] / "src/scouts/sources"
    for f in src.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "import httpx" not in text and "AsyncClient" not in text, f.name


async def test_non_json_error_from_proxy_becomes_source_error(fake_tools, tools):
    fake_tools.on(HN_PATH, httpx.Response(502, text="<html>bad gateway</html>"))
    client = tools()
    with pytest.raises(SourceError, match="502"):
        await client.fetch("https://hn.algolia.com/api/v1/search_by_date", "hackernews")
    assert len(fake_tools.calls) == 3  # bounded retries, then give up


def test_month_windows_cover_range_without_gaps():
    since = 1_735_689_600  # 2025-01-01T00:00:00Z
    until = 1_741_000_000  # 2025-03-03
    w = hn.month_windows(since, until)
    assert [e - s > 0 for s, e in w] == [True] * 3
    assert w[-1][0] == since and w[0][1] == until  # newest first, ends exactly at `until`
    assert all(w[i][0] == w[i + 1][1] for i in range(len(w) - 1))  # contiguous


async def test_backfill_queries_each_month_and_saves_cursor(repo, fake_tools, tools):
    fake_tools.on(HN_PATH, ok(fixture("hn_ask_page")))
    import time as _t
    since = int(_t.time()) - 75 * 86400
    r = await run_source("hackernews", repo, tools(), CFG, max_pages=1, since_ts=since,
                         per_month_pages=1)
    filters = [c["params"]["numericFilters"] for c in fake_tools.calls]
    assert r.error is None and len(filters) >= 2 * 3  # 2 feeds x >= 3 months
    assert all(f.startswith("created_at_i>=") for f in filters)
    assert (await repo.get_cursor("hackernews"))["ask_hn"] > 0
