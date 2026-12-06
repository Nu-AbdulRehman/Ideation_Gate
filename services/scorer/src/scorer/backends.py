"""Local model backends (M10 design §3). Both return the model's raw text answer."""

from __future__ import annotations

import asyncio
from typing import Any, Protocol

import httpx

MAX_NEW_TOKENS = 300  # a label is about 100 tokens; this stops a runaway answer


class BackendError(RuntimeError):
    """The local model could not be reached or sent a malformed body (not the answer's fault)."""


class Backend(Protocol):
    name: str

    async def generate(self, messages: list[dict[str, str]], fmt: dict[str, Any]) -> str: ...

    async def warm_up(self) -> None: ...

    async def ping(self) -> None: ...


class OllamaBackend:
    def __init__(self, url: str, model: str, timeout_s: float,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.name = f"ollama:{model}"
        self.model = model
        self._client = httpx.AsyncClient(base_url=url.rstrip("/"), timeout=timeout_s,
                                         transport=transport)

    async def generate(self, messages: list[dict[str, str]], fmt: dict[str, Any]) -> str:
        try:
            resp = await self._client.post("/api/chat", json={
                "model": self.model, "messages": messages, "format": fmt, "stream": False,
                "keep_alive": "30m", "options": {"temperature": 0, "seed": 42, "num_ctx": 8192,
                            "num_predict": MAX_NEW_TOKENS},
            })
            resp.raise_for_status()
            content = resp.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise BackendError(type(exc).__name__) from exc
        if not isinstance(content, str):
            raise BackendError("message.content is not a string")
        return content

    async def warm_up(self) -> None:
        await self.generate(
            [{"role": "user", "content": 'Reply with {"score": null, "confidence": 0, '
              '"evidence_ids": [], "reason": "warm-up"}'}],
            {"type": "object"})

    async def ping(self) -> None:
        """Cheap liveness check for /ready after the first warm-up: is Ollama still there?"""
        try:
            (await self._client.get("/api/tags")).raise_for_status()
        except httpx.HTTPError as exc:
            raise BackendError(type(exc).__name__) from exc

    async def aclose(self) -> None:
        await self._client.aclose()


class LlamaCppBackend:
    """llama-cpp-python in the pod with the Q4 GGUF (used if the GPU path fails)."""

    def __init__(self, gguf_path: str, timeout_s: float = 60.0) -> None:
        self.timeout_s = timeout_s
        from llama_cpp import Llama  # heavy and optional: only this backend needs it

        self.name = "llamacpp:" + gguf_path.rsplit("/", 1)[-1]
        self._llm = Llama(model_path=gguf_path, n_ctx=8192, n_gpu_layers=0, seed=42,
                          verbose=False)

    async def generate(self, messages: list[dict[str, str]], fmt: dict[str, Any]) -> str:
        def run() -> str:
            res: Any = self._llm.create_chat_completion(
                messages=messages, temperature=0, max_tokens=MAX_NEW_TOKENS,
                response_format={"type": "json_object", "schema": fmt})
            return str(res["choices"][0]["message"]["content"])

        try:
            return await asyncio.wait_for(asyncio.to_thread(run), timeout=self.timeout_s)
        except Exception as exc:  # llama.cpp raises plain RuntimeError/ValueError
            raise BackendError(type(exc).__name__) from exc

    async def warm_up(self) -> None:
        await self.generate([{"role": "user", "content": "Reply with {}"}], {"type": "object"})

    async def ping(self) -> None:
        return None  # in-process: if the process is up, so is the model
