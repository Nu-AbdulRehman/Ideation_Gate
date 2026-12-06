"""Orchestrator client error mapping (no database needed)."""

from __future__ import annotations

import httpx
import pytest

from gateway.clients.upstream import OrchestratorClient
from gateway.services.errors import ServiceError


def client_answering(status: int) -> OrchestratorClient:
    transport = httpx.MockTransport(lambda req: httpx.Response(status, json={}))
    return OrchestratorClient("http://orchestrator:8000", httpx.AsyncClient(transport=transport))


@pytest.mark.parametrize("status,code,error", [
    (501, 501, "not_available"),          # a workflow M3 has not built yet
    (409, 409, "wrong_run_state"),
    (500, 503, "orchestrator_unavailable"),
    (422, 503, "orchestrator_unavailable"),
])
async def test_orchestrator_answers_map_to_clear_errors(status, code, error):
    with pytest.raises(ServiceError) as exc:
        await client_answering(status).post("/runs", {})
    assert (exc.value.status, exc.value.code) == (code, error)


async def test_accepted_is_not_an_error():
    await client_answering(202).post("/runs", {})
