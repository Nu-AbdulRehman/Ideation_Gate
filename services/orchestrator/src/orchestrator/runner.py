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


class RunStopped(Exception):
    """The run ends in `state` with a user-readable message (never a stack trace, §1.21)."""

    def __init__(self, state: str, message: str) -> None:
        super().__init__(message)
        self.state, self.message = state, message


class Ctx:
    """One run's mutable state: ids, spend, and the step counter."""

    def __init__(self, run_id: str, kind: str, spent: dict[str, float] | None = None,
                 within: Ctx | None = None) -> None:
        """`within`: the run this one belongs to (a Discover child). A child spends from the
        same budget as its parent, never from a fresh one (CLAUDE.md §1.10)."""
        self.run_id, self.kind = run_id, kind
        self.top: Ctx = within.top if within else self
        self.spent: dict[str, float] = (
            within.spent if within else spent or {"steps": 0, "tokens": 0, "usd": 0.0, "pages": 0})
        self.step_id = 0
        self.parent: int | None = None
        self._extensions = 0
        # Degraded-result flags the gateway's cache reads (CLAUDE.md §1.11): validation_failed,
        # fallback_errored, source_outage. A run that sets one is never cached.
        self.flags: set[str] = set()

    @property
    def extensions(self) -> int:
        """Times the user approved going over budget; each adds one more budget. Shared by a
        run and its children."""
        return self.top._extensions

    @extensions.setter
    def extensions(self, value: int) -> None:
        self.top._extensions = value


class Runner:
    def __init__(self, store: Store, up: Upstreams, budgets: dict[str, Any],
                 trace: TraceClient | None = None, wait_timeout_s: float = 900.0,
                 max_extensions: int = 2) -> None:
        self.store, self.up, self.budgets = store, up, budgets
        self.trace = trace
        self.wait_timeout_s, self.max_extensions = wait_timeout_s, max_extensions
        self.answered: dict[str, dict[str, str]] = {}  # run -> {question/approval id: value}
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
        state, result = "FAILED", dict[str, Any](error="internal error")
        try:
            result = await work(ctx)
            state = "DONE"
        except RunStopped as stop:
            state, result = stop.state, {"error": stop.message}
        except UpstreamError as exc:
            if exc.rate_limited:  # #75: say what happened; the user can retry in a minute
                log.warning("run %s: %s rate-limited by the hosted model", ctx.run_id, exc.name)
                result = {"error": "the hosted model's rate limit was reached; try again in about"
                          " a minute", "dependency": exc.name, "rate_limited": True}
            else:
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
    async def step(self, ctx: Ctx, state: str, agent: str | None = None):  # type: ignore[no-untyped-def,unused-ignore]
        """One state transition: budget check, commit, event, trace, timing."""
        ctx.step_id += 1
        ctx.spent["steps"] += 1
        if ctx.spent["steps"] > self._limit(ctx, "max_steps"):
            await self._ask_to_continue(ctx, "steps")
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

    def _limit(self, ctx: Ctx, key: str) -> float:
        return float(self.budgets["per_run"][key]) * (1 + ctx.extensions)

    async def _ask_to_continue(self, ctx: Ctx, what: str) -> None:
        """Over budget: stop and ask (CLAUDE.md §1.10). Approve adds one more budget; decline,
        or no answer, ends the run in STOPPED_BUDGET."""
        if ctx.extensions >= self.max_extensions:
            raise RunStopped("STOPPED_BUDGET", f"the run used up its {what} budget")
        top = ctx.top  # the user is waiting on the run they started, not on a child
        pending = {"id": f"{top.run_id}-b{ctx.extensions + 1}", "action": "continue_over_budget",
                   "reason": f"the run reached its {what} budget", "spent": dict(ctx.spent),
                   "estimate": {"pages": 0, "tokens": 0, "usd": 0.0}, "remaining": {}}
        decision = await self.wait_for(top, "WAIT_APPROVAL", "pending_approval", pending,
                                       "approval")
        if decision != "approve":
            raise RunStopped("STOPPED_BUDGET", f"stopped at the {what} budget at your request")
        ctx.extensions += 1

    async def charge(self, ctx: Ctx, tokens: float = 0, usd: float = 0.0,
                     pages: float = 0) -> None:
        ctx.spent["tokens"] += tokens
        ctx.spent["usd"] = round(ctx.spent["usd"] + usd, 6)
        ctx.spent["pages"] += pages
        # Pages are gated by M12 before a deep search and counted by M5 per run; this method
        # only enforces tokens and cost.
        # The live panel shows spend against the budget as it grows (U3).
        await self.store.emit(ctx.run_id, "cost", {
            "spent_usd": ctx.spent["usd"], "budget_usd": self._limit(ctx, "max_cost_usd"),
            "tokens": ctx.spent["tokens"], "pages": ctx.spent["pages"]})
        while (ctx.spent["tokens"] > self._limit(ctx, "max_tokens")
               or ctx.spent["usd"] > self._limit(ctx, "max_cost_usd")):
            await self._ask_to_continue(ctx, "token or cost")

    async def charge_usage(self, ctx: Ctx, usage: Any) -> None:
        """Add the tokens and cost a downstream response reports as `usage` (M9, M10, M8, M12).
        A missing or malformed block costs nothing; it never breaks the run."""
        if not isinstance(usage, dict):
            return
        try:
            tokens, usd = float(usage.get("tokens") or 0), float(usage.get("usd") or 0)
        except (TypeError, ValueError):
            return
        if tokens > 0 or usd > 0:
            await self.charge(ctx, tokens=tokens, usd=usd)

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
            value = await asyncio.wait_for(fut, self.wait_timeout_s)
            self._remember(ctx.run_id, pending["id"], value)
            return value
        except TimeoutError as exc:
            minutes = self.wait_timeout_s / 60
            raise RunStopped("FAILED", f"no answer in {minutes:.0f} minutes; run it again") from exc
        finally:
            self.waiters.pop(ctx.run_id, None)
            await self.store.update_run(ctx.run_id, **{pending_field: None})

    def _remember(self, run_id: str, pending_id: str, value: str) -> None:
        self.answered.setdefault(run_id, {})[pending_id] = value
        while len(self.answered) > 500:  # bounded: forget the oldest run
            self.answered.pop(next(iter(self.answered)))

    def resume(self, run_id: str, pending_id: str, value: str) -> bool:
        """False (HTTP 409) when the run isn't waiting for exactly this question/approval.
        An exact repeat of an answer already taken is accepted again (the gateway retries)."""
        if self.answered.get(run_id, {}).get(pending_id) == value:
            return True
        waiting = self.waiters.get(run_id)
        if waiting is None or waiting[0] != pending_id or waiting[1].done():
            return False
        waiting[1].set_result(value)
        self._remember(run_id, pending_id, value)
        return True
