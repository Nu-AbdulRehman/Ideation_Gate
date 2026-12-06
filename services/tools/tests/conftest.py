from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import fakeredis
import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from tools.config import Settings
from tools.main import create_app

ROOT = Path(__file__).resolve().parents[3]

ROBOTS = {
    "hn.algolia.com": httpx.Response(404, text="nope"),
    "hacker-news.firebaseio.com": httpx.Response(
        200, text="User-agent: *\nAllow: /*.json$\nAllow: /*.json?*$\nDisallow: /\n"),
    "api.github.com": httpx.Response(404, json={"message": "Not Found"}),
    "api.producthunt.com": httpx.Response(200, text="User-agent: *\nDisallow: /auth/*\n"),
    "oauth.reddit.com": httpx.Response(200, text="User-Agent: *\nDisallow: /\n"),
}


class Upstream:
    """Recorded responses keyed by host+path; counts every request (no real network)."""

    def __init__(self) -> None:
        self.routes: dict[str, Callable[[httpx.Request], httpx.Response]] = {}
        self.requests: list[httpx.Request] = []

    def on(self, url: str, resp: httpx.Response | Callable[[httpx.Request], httpx.Response]):
        self.routes[url] = resp if callable(resp) else (lambda _r, _x=resp: _x)

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        if req.url.path == "/robots.txt":
            return ROBOTS[req.url.host]
        handler = self.routes.get(f"{req.url.host}{req.url.path}")
        if handler is None:
            return httpx.Response(404, json={"error": "no fixture"})
        return handler(req)

    def hits(self, path: str) -> int:
        return sum(1 for r in self.requests if r.url.path == path)


@pytest.fixture
def upstream() -> Upstream:
    return Upstream()


@pytest.fixture
def make_client(upstream: Upstream, tmp_path: Path):
    def _make(max_pages: int = 40, groq_key: str | None = "gsk_test_SECRET",
              github_token: str | None = "ghp_test_SECRET", provider: str = "groq",
              gemini_key: str | None = None) -> TestClient:
        budgets = yaml.safe_load((ROOT / "config/budgets.yaml").read_text())
        budgets["per_run"]["max_pages"] = max_pages
        bpath = tmp_path / "budgets.yaml"
        bpath.write_text(yaml.safe_dump(budgets))
        models = yaml.safe_load((ROOT / "config/models.yaml").read_text())
        models["hosted_provider"] = provider
        mpath = tmp_path / "models.yaml"
        mpath.write_text(yaml.safe_dump(models))
        settings = Settings(
            redis_url="redis://unused",
            sources_config=ROOT / "config/sources.yaml",
            models_config=mpath,
            budgets_config=bpath,
            groq_api_key=groq_key,
            gemini_api_key=gemini_key,
            github_token=github_token,
        )
        app = create_app(
            settings,
            redis=fakeredis.FakeAsyncRedis(),
            client=httpx.AsyncClient(transport=httpx.MockTransport(upstream)),
        )
        client = TestClient(app)
        client.__enter__()  # run lifespan
        sleeps: list[float] = []

        async def fake_sleep(s: float) -> None:
            sleeps.append(s)

        app.state.fetcher.store.clock = lambda: 1_000_000.0  # no window edge mid-test
        app.state.fetcher.sleep = fake_sleep
        app.state.llm.sleep = fake_sleep
        client.sleeps = sleeps  # type: ignore[attr-defined]
        return client

    return _make
