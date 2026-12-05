"""M6 calls the agents need: complaints for the gap analyst, similar products for the
renamed-copy filter (M8 design §3). A kb that is down raises AgentFailed("kb")."""

from __future__ import annotations

from typing import Any

import httpx
from common.http import call

from agents.llm import AgentFailed


class KB:
    def __init__(self, client: httpx.AsyncClient, url: str) -> None:
        self.client, self.url = client, url.rstrip("/")

    async def _post(self, path: str, body: dict[str, Any]) -> Any:
        try:
            resp = await call(self.client, "POST", f"{self.url}{path}", json=body)
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AgentFailed("kb") from exc

    async def complaints(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        data = await self._post("/search", {"query": query[:1000], "k": k,
                                            "filters": {"kind": ["complaint"]}})
        return [{"id": i["evidence_id"], "source": i["source"], "quote": i["quote"]}
                for i in data.get("items", [])]

    async def similar_products(self, text: str, k: int = 3) -> list[dict[str, Any]]:
        data = await self._post("/similar", {"text": text[:4000], "k": k, "products_only": True})
        items: list[dict[str, Any]] = data.get("items", [])
        return items
