"""Policy Copilot conversation loop.

Order of checks for one user message:
1. Secret screen: text that looks like a credential is never sent or logged.
2. Scope screen: questions about things the model cannot represent are refused.
3. Tool loop (max ``copilot.max_tool_rounds``): the model proposes scenarios only
   through ``propose_scenario``; an invalid proposal goes back once with the
   validation errors, and a second failure becomes a clarifying question.
4. Narration guardrail: every number in the reply must match a tool result.
   One regeneration is allowed, then a templated narrative replaces the text.

The loop yields events (dicts) that the API streams to the browser. Final text
is only emitted after verification, so unverified numbers are never shown.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from kerbiq.config import CopilotParams

from .guard import MODEL_SCOPE, contains_secret, scope_refusal
from .llm import LLMClient, LLMError, LLMTimeout
from .narrative import templated_answer
from .tools import CopilotTools, tool_schemas
from .verify import footnote, verify_text

Event = dict[str, Any]

SYSTEM_PROMPT = """You are the KerbIQ Policy Copilot for city officials and researchers.
{scope}

Rules:
- Propose scenarios ONLY by calling propose_scenario. Use only the policies and parameters it lists,
  within their ranges. If the user asks for something the model cannot represent, say so plainly and
  suggest the closest kerb policy question instead.
  If a request is ambiguous, ask one short question.
- To get numbers, PREFER EXISTING RUNS: compare_runs, get_bay_stats and get_pareto_summary on the
  runs listed below answer most questions in seconds. Call run_scenario only for a new proposal
  or when the user explicitly asks to run something (it takes minutes). Judge a policy run by
  comparing it with demo_batch_baseline.
- Every number you write must appear in a tool result in this conversation (you may round it).
  Never estimate, extrapolate or recall numbers. Do not write a number you did not get from a tool.
- Answer with markdown sections: "## Headline" (one sentence),
  "## Findings" (exactly three bullets),
  "## Trade-offs", "## Caveats" (seeds used, model scope). Under 220 words. Plain language.
Existing runs, usable directly as run ids: {runs}."""


class CopilotAgent:
    """Runs one user turn against an LLM client and the tool backend."""

    def __init__(self, llm: LLMClient | None, tools: CopilotTools, params: CopilotParams) -> None:
        self.llm, self.tools, self.params = llm, tools, params

    async def answer(
        self, question: str, history: list[dict[str, str]] | None = None
    ) -> AsyncIterator[Event]:
        if contains_secret(question):
            yield self._final(
                "That message looks like it contains a credential, so it was not sent "
                "to the model or logged. Remove it and ask again.",
                kind="blocked",
            )
            return
        refusal = scope_refusal(question)
        if refusal:
            yield self._final(refusal, kind="refusal")
            return
        if self.llm is None:
            yield {
                "type": "error",
                "code": "offline",
                "message": "The Copilot model is not configured.",
            }
            return

        runs = ", ".join(self.tools.available_runs()) or "none yet (use run_scenario)"
        system = SYSTEM_PROMPT.format(scope=MODEL_SCOPE, runs=runs)
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
        messages += [
            {"role": m["role"], "content": m["content"]}
            for m in (history or [])[-8:]
            if m.get("role") in ("user", "assistant") and not contains_secret(m.get("content", ""))
        ]
        messages.append({"role": "user", "content": question})
        results: list[tuple[str, dict[str, Any]]] = []
        events: asyncio.Queue[Event] = asyncio.Queue()
        repaired = regenerated = False
        schemas = tool_schemas(self.params)

        async def progress(ev: Event) -> None:
            await events.put(ev)

        for _ in range(self.params.max_tool_rounds):
            yield {"type": "status", "text": "Thinking…"}
            try:
                reply = await self.llm.complete(messages, schemas)
            except LLMTimeout:
                yield self._fallback(results, "The model timed out.")
                return
            except LLMError as exc:
                yield self._fallback(results, str(exc))
                return

            if reply.tool_calls:
                messages.append(
                    {
                        "role": "assistant",
                        "content": reply.content or None,
                        "tool_calls": [
                            {
                                "id": c.id,
                                "type": "function",
                                "function": {"name": c.name, "arguments": c.arguments},
                            }
                            for c in reply.tool_calls
                        ],
                    }
                )
                clarify: list[str] | None = None
                for call in reply.tool_calls:
                    yield {"type": "tool", "name": call.name, "status": "started"}
                    try:
                        args = json.loads(call.arguments or "{}")
                        if not isinstance(args, dict):
                            raise ValueError("arguments must be an object")
                    except (json.JSONDecodeError, ValueError) as exc:
                        res: dict[str, Any] = {
                            "ok": False,
                            "errors": [f"arguments are not valid JSON: {exc}"],
                        }
                    else:
                        res = await self.tools.call(call.name, args, progress)
                    while not events.empty():
                        yield events.get_nowait()
                    results.append((call.name, res))
                    yield {
                        "type": "tool",
                        "name": call.name,
                        "status": "error" if ("error" in res or res.get("ok") is False) else "done",
                    }
                    if call.name == "propose_scenario" and res.get("ok") is False:
                        if repaired:
                            clarify = res.get("errors", [])
                        repaired = True
                        res = {
                            **res,
                            "instruction": "Fix these errors and call propose_scenario once more.",
                        }
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.id,
                            "content": json.dumps(res, default=str),
                        }
                    )
                if clarify is not None:
                    yield self._final(
                        "I couldn't turn that into a valid scenario. The model can't accept: "
                        + "; ".join(clarify[:4])
                        + ". Could you say what you'd like instead (for example a "
                        "value within the allowed range)?",
                        kind="clarification",
                    )
                    return
                continue

            text = reply.content.strip()
            tool_data = {f"{i}:{n}": r for i, (n, r) in enumerate(results)}
            verdict = verify_text(text, tool_data, question, self.params.verifier_rel_tol)
            if verdict.ok:
                annotated, notes = footnote(text, verdict)
                yield self._final(annotated, notes=notes, kind="answer")
                return
            if not regenerated:
                regenerated = True
                yield {"type": "status", "text": "Checking numbers…"}
                messages.append({"role": "assistant", "content": text})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your answer contains numbers that are not in any tool result: "
                            + ", ".join(verdict.unverified[:10])
                            + ". Rewrite it using only numbers that appear in the tool results,"
                            + " or omit them."
                        ),
                    }
                )
                continue
            yield self._fallback(
                results,
                "numbers not found in the results: " + ", ".join(verdict.unverified[:6]),
            )
            return
        yield self._fallback(results, "The question needed more steps than allowed.")

    @staticmethod
    def _final(text: str, *, notes: list[dict[str, str]] | None = None, kind: str) -> Event:
        return {
            "type": "final",
            "kind": kind,
            "text": text,
            "footnotes": notes or [],
            "verified": True,
        }

    @staticmethod
    def _fallback(results: list[tuple[str, dict[str, Any]]], reason: str) -> Event:
        return {
            "type": "final",
            "kind": "fallback",
            "text": templated_answer(results),
            "footnotes": [],
            "verified": True,
            "reason": reason,
        }
