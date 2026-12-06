"""Policy Copilot endpoints: chat (server-sent events), status and policy brief.

Security: the provider key comes from the environment only and never leaves the
server (status reports just the model id and provider host). Requests are rate
limited per client. Prompts are never logged: logs carry a request id, tool
names, outcome kind and timing only.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from kerbiq.api.paths import get_root, get_store
from kerbiq.api.routes_lab import compare, run_summary
from kerbiq.api.store import RunStore
from kerbiq.config import CopilotParams, SimParams
from kerbiq.copilot.llm import client_from_env
from kerbiq.copilot.narrative import policy_brief

if TYPE_CHECKING:  # imported lazily at runtime: kerbiq.copilot.tools imports kerbiq.api
    from kerbiq.copilot.agent import CopilotAgent

router = APIRouter(prefix="/copilot", tags=["copilot"])
log = logging.getLogger("kerbiq.copilot")
Store = Annotated[RunStore, Depends(get_store)]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


class CopilotStatus(BaseModel):
    available: bool
    model: str | None = None
    provider: str | None = None
    run_seeds: int = Field(description="Seeds per Copilot run (copilot.default_run_seeds)")


class BriefRequest(BaseModel):
    run_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.-]{1,120}$")
    a: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.-]{1,120}$")
    b: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.-]{1,120}$")


class BriefResponse(BaseModel):
    markdown: str


class RateLimiter:
    """Sliding-window limit per client key (in memory; one API process)."""

    def __init__(self, max_requests: int, window_s: float) -> None:
        self.max, self.window = max_requests, window_s
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.max:
            return False
        q.append(now)
        return True


def _params(request: Request) -> CopilotParams:
    cached = getattr(request.app.state, "copilot_params", None)
    if cached is None:
        root = get_root(request)
        cal = root / "config/params.calibrated.yaml"
        cached = SimParams.load(cal if cal.exists() else root / "config/params.yaml").copilot
        request.app.state.copilot_params = cached
    p: CopilotParams = cached
    return p


def _agent(request: Request) -> CopilotAgent:
    from kerbiq.copilot.agent import CopilotAgent
    from kerbiq.copilot.tools import CopilotTools

    st = request.app.state
    if getattr(st, "copilot_agent", None) is None:
        p = _params(request)
        llm = getattr(st, "copilot_llm", None)
        if llm is None:
            llm = client_from_env(
                timeout_s=p.request_timeout_s, max_tokens=p.max_tokens, temperature=p.temperature
            )
        st.copilot_agent = CopilotAgent(
            llm, CopilotTools(get_store(request), get_root(request), p), p
        )
    agent: CopilotAgent = st.copilot_agent
    return agent


def _check_rate(request: Request) -> None:
    st = request.app.state
    if getattr(st, "copilot_limiter", None) is None:
        p = _params(request)
        st.copilot_limiter = RateLimiter(p.rate_limit_requests, p.rate_limit_window_s)
    client = request.client.host if request.client else "unknown"
    if not st.copilot_limiter.allow(client):
        raise HTTPException(
            status_code=429, detail="Too many Copilot requests; wait a minute and try again."
        )


@router.get("/status", response_model=CopilotStatus)
async def copilot_status(request: Request) -> CopilotStatus:
    agent = _agent(request)
    seeds = _params(request).default_run_seeds
    if agent.llm is None:
        return CopilotStatus(available=False, run_seeds=seeds)
    return CopilotStatus(
        available=True,
        run_seeds=seeds, model=agent.llm.model, provider=getattr(agent.llm, "provider_host", None)
    )


@router.post("/chat")
async def copilot_chat(req: ChatRequest, request: Request) -> StreamingResponse:
    """Stream events (status, tool, proposal, run, final, error), one JSON per SSE message."""
    _check_rate(request)
    agent = _agent(request)
    rid = uuid.uuid4().hex[:8]

    async def stream() -> AsyncIterator[bytes]:
        t0, tools, kind = time.monotonic(), [], "error"
        try:
            async for ev in agent.answer(req.message, [t.model_dump() for t in req.history]):
                if ev["type"] == "tool" and ev["status"] == "started":
                    tools.append(ev["name"])
                if ev["type"] == "final":
                    kind = ev["kind"]
                yield f"data: {json.dumps(ev, default=str)}\n\n".encode()
        except Exception as exc:  # noqa: BLE001 — report, never leak internals
            log.warning("copilot %s failed: %s", rid, type(exc).__name__)
            err = {"type": "error", "code": "internal", "message": "Copilot error"}
            yield f"data: {json.dumps(err)}\n\n".encode()
        log.info("copilot %s kind=%s tools=%s %.1fs", rid, kind, tools, time.monotonic() - t0)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/brief", response_model=BriefResponse)
async def copilot_brief(req: BriefRequest, request: Request, store: Store) -> BriefResponse:
    """One-page markdown brief for a run or a comparison; every figure read from run outputs."""
    _check_rate(request)
    if req.a and req.b:
        sa, sb = await run_summary(req.a, store), await run_summary(req.b, store)
        cmp = await compare(store, req.a, req.b)
        kpis: dict[str, Any] = {k: v.model_dump() for k, v in cmp.kpis.items()}
        md = policy_brief(
            sa.scenario_card or {"scenario_name": sa.scenario_name},
            sb.scenario_card or {"scenario_name": sb.scenario_name},
            kpis,
            compare_mode=True,
        )
    elif req.run_id:
        s = await run_summary(req.run_id, store)
        if s.status != "completed":
            raise HTTPException(status_code=409, detail=f"Run {req.run_id} is {s.status}")
        kpis = {k: v.model_dump() for k, v in s.kpis.items()}
        md = policy_brief(
            None, s.scenario_card or {"scenario_name": s.scenario_name}, kpis, compare_mode=False
        )
    else:
        raise HTTPException(status_code=422, detail="Give run_id, or a and b")
    return BriefResponse(markdown=md)
