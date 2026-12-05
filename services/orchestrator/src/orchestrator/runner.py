"""The workflow engine: runs execute as asyncio tasks, every transition is committed, traced and
published (M3 design §2, §5, §7). The Validate, Challenge and What-if machines live in
`workflows.py`; this file owns what they share: steps, budgets, pauses and failure states."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from prometheus_client import Counter, Histogram

from common.trace import TraceClient
from contracts import TraceRecord
from orchestrator.clients import UpstreamError, Upstreams
from orchestrator.store import Store

log = logging.getLogger("orchestrator")
RUNS = Counter("runs_total", "Runs by kind and final state", ["kind", "state"])
STEP_SECONDS = Histogram("run_step_seconds", "Step latency", ["state"])
WAIT_TIMEOUT_S = 900.0  # a paused run waits 15 minutes for its user, then fails cleanly


class RunStopped(Exception):
    """The run ends in `state` with a user-readable message (never a stack trace, §1.21)."""

    def __init__(self, state: str, message: str) -> None:
        super().__init__(message)
        self.state, self.message = state, message


class Ctx:
    """One run's mutable state: ids, spend, and the step counter."""

    def __init__(self, run_id: str, kind: str, spent: dict[str, float] | None = None) -> None:
        self.run_id, self.kind = run_id, kind
        self.spent: dict[str, float] = spent or {"steps": 0, "tokens": 0, "usd": 0.0, "pages": 0}
        self.step_id = 0
        self.parent: int | None = None


class Runner:
    def __init__(self, store: Store, up: Upstreams, budgets: dict[str, Any],
                 trace: TraceClient | None = None) -> None:
        self.store, self.up, self.budgets = store, up, budgets
        self.trace = trace
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.waiters: dict[str, tuple[str, asyncio.Future[str]]] = {}  # run -> (id, answer)

    # ---- starting and finishing ----

    def start(self, run_id: str, kind: str,
              work: Callable[[Ctx], Awaitable[dict[str, Any]]]) -> bool:
        """Schedule a run; False if this run_id already runs (the gateway retries POSTs)."""
        if run_id in self.tasks:
            return False
        self.tasks[run_id] = asyncio.create_task(self._drive(run_id, kind, work))
        return True

    async def _drive(self, run_id: str, kind: str,
                     work: Callable[[Ctx], Awaitable[dict[str, Any]]]) -> None:
        await self.execute(Ctx(run_id, kind), work)
        self.tasks.pop(run_id, None)

    async def execute(self, ctx: Ctx, work: Callable[[Ctx], Awaitable[dict[str, Any]]]
                      ) -> tuple[str, dict[str, Any]]:
        """Run `work` to its end and record the end state; never raises. Child runs (Discover's
        validations) call this directly and wait for it."""
        state, result = "FAILED", {"error": "internal error"}
        try:
            result = await work(ctx)
            state = "DONE"
        except RunStopped as stop:
            state, result = stop.state, {"error": stop.message}
        except UpstreamError as exc:
            log.warning("run %s: %s did not answer", ctx.run_id, exc.name)
            result = {"error": f"{exc.name} did not answer; try again", "dependency": exc.name}
        except Exception:
            log.exception("run %s crashed", ctx.run_id)
        try:
            await self.store.update_run(ctx.run_id, state=state, result=result, spent=ctx.spent,
                                        pending_question=None, pending_approval=None)
            event = "done" if state == "DONE" else "error"
            await self.store.emit(ctx.run_id, event, {"state": state, **(
                {"result": result} if state == "DONE" else {"message": result.get("error")})})
        except Exception:
            log.exception("run %s: could not record the end state", ctx.run_id)
        RUNS.labels(ctx.kind, state).inc()
        self.waiters.pop(ctx.run_id, None)
        return state, result

    # ---- steps ----

    @asynccontextmanager
    async def step(self, ctx: Ctx, state: str, agent: str | None = None):  # type: ignore[no-untyped-def]
        """One state transition: budget check, commit, event, trace, timing."""
        ctx.step_id += 1
        ctx.spent["steps"] += 1
        if ctx.spent["steps"] > self.budgets["per_run"]["max_steps"]:
            raise RunStopped("STOPPED_BUDGET", "the run used up its step budget")
        sid, started = ctx.step_id, time.perf_counter()
        await self.store.update_run(ctx.run_id, state=state, spent=ctx.spent)
        await self.store.step(ctx.run_id, sid, state, agent, "running")
        await self.store.emit(ctx.run_id, "step", {"state": state, "step_id": sid,
                                                     "agent": agent or "m3"})
        status = "ok"
        try:
            yield sid
        except BaseException:
            status = "failed"
            raise
        finally:
            elapsed = time.perf_counter() - started
            STEP_SECONDS.labels(state).observe(elapsed)
            with contextlib.suppress(Exception):
                await self.store.step(ctx.run_id, sid, state, agent, status)
            if self.trace:
                self.trace.emit(TraceRecord(
                    run_id=ctx.run_id, step_id=sid, parent_step=ctx.parent, agent=agent or "m3",
                    kind="decision", tool=state, latency_ms=elapsed * 1000,
                    error=None if status == "ok" else "step failed", ts=datetime.now(UTC)))

    async def charge(self, ctx: Ctx, tokens: float = 0, usd: float = 0.0,
                     pages: float = 0) -> None:
        ctx.spent["tokens"] += tokens
        ctx.spent["usd"] = round(ctx.spent["usd"] + usd, 6)
        ctx.spent["pages"] += pages
        per = self.budgets["per_run"]
        # The live panel shows spend against the budget as it grows (U3).
        await self.store.emit(ctx.run_id, "cost", {
            "spent_usd": ctx.spent["usd"], "budget_usd": per["max_cost_usd"],
            "tokens": ctx.spent["tokens"], "pages": ctx.spent["pages"]})
        if ctx.spent["tokens"] > per["max_tokens"] or ctx.spent["usd"] > per["max_cost_usd"]:
            raise RunStopped("STOPPED_BUDGET", "the run used up its token or cost budget")

    # ---- pausing for the user (U4, U5) ----

    async def wait_for(self, ctx: Ctx, state: str, pending_field: str, pending: dict[str, Any],
                       event: str) -> str:
        """Pause in `state` until the user answers; returns the answer string."""
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[str] = loop.create_future()
        self.waiters[ctx.run_id] = (pending["id"], fut)
        await self.store.update_run(ctx.run_id, state=state, **{pending_field: pending})
        await self.store.emit(ctx.run_id, event, pending)
        try:
            return await asyncio.wait_for(fut, WAIT_TIMEOUT_S)
        except TimeoutError as exc:
            raise RunStopped("FAILED", "no answer in 15 minutes; run it again") from exc
        finally:
            self.waiters.pop(ctx.run_id, None)
            await self.store.update_run(ctx.run_id, **{pending_field: None})

    def resume(self, run_id: str, pending_id: str, value: str) -> bool:
        """False (HTTP 409) when the run isn't waiting for exactly this question/approval."""
        waiting = self.waiters.get(run_id)
        if waiting is None or waiting[0] != pending_id or waiting[1].done():
            return False
        waiting[1].set_result(value)
        return True
