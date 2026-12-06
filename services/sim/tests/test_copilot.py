"""Policy Copilot tests with a scripted model (no network, no API key).

Tool results come from tests/copilot_questions.yaml (labelled sample data);
propose_scenario always runs the real validator.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from kerbiq.config import CopilotParams
from kerbiq.copilot.agent import CopilotAgent
from kerbiq.copilot.guard import check_proposal, contains_secret, scope_refusal
from kerbiq.copilot.llm import LLMError, LLMReply, LLMTimeout, OpenAICompatClient, ToolCall
from kerbiq.copilot.tools import CopilotTools, ProgressFn, tool_schemas
from kerbiq.copilot.verify import extract_numbers, footnote, verify_text

QUESTIONS = yaml.safe_load((Path(__file__).parent / "copilot_questions.yaml").read_text())


class ScriptedLLM:
    """Returns scripted replies in order and records every request."""

    model = "scripted-test-model"

    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script, self.calls = list(script), 0
        self.requests: list[list[dict[str, Any]]] = []

    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None
    ) -> LLMReply:
        self.calls += 1
        self.requests.append(json.loads(json.dumps(messages)))
        if not self.script:
            raise AssertionError("model called more times than scripted")
        step = self.script.pop(0)
        if step.get("raise") == "timeout":
            raise LLMTimeout("timed out")
        if step.get("raise") == "error":
            raise LLMError("HTTP 500")
        if "tool_calls" in step:
            return LLMReply(
                tool_calls=[
                    ToolCall(
                        id=f"c{self.calls}_{i}",
                        name=c["name"],
                        arguments=c.get("raw_args")
                        if "raw_args" in c
                        else json.dumps(c.get("args", {})),
                    )
                    for i, c in enumerate(step["tool_calls"])
                ]
            )
        return LLMReply(content=str(step["text"]))


class SampleTools(CopilotTools):
    """Real proposal validation; canned results for tools that would read run outputs."""

    def __init__(self, results: dict[str, Any]) -> None:
        super().__init__(store=None, root=Path("."), params=CopilotParams())  # type: ignore[arg-type]
        self.results = results

    def known_bays(self) -> set[str] | None:
        return {"429415637_429415634_0_R_0"}

    def available_runs(self) -> list[str]:
        return ["demo_batch_baseline", "demo_batch_combined_example"]

    async def call(self, name: str, args: dict[str, Any], progress: ProgressFn) -> dict[str, Any]:
        if name == "propose_scenario":
            return await super().call(name, args, progress)
        return dict(self.results.get(name, {"error": f"{name} not available in this test"}))


def _run(agent: CopilotAgent, question: str) -> list[dict[str, Any]]:
    async def go() -> list[dict[str, Any]]:
        return [ev async for ev in agent.answer(question)]

    return asyncio.run(go())


@pytest.mark.parametrize("case", QUESTIONS["cases"], ids=[c["id"] for c in QUESTIONS["cases"]])
def test_copilot_questions_end_to_end(case: dict[str, Any]) -> None:
    llm = ScriptedLLM(case["script"])
    agent = CopilotAgent(llm, SampleTools(case.get("tool_results", {})), CopilotParams())
    events = _run(agent, case["question"])
    final = [e for e in events if e["type"] == "final"]
    assert len(final) == 1, events
    f, exp = final[0], case["expect"]
    assert f["kind"] == exp["kind"], f
    assert llm.calls == exp["llm_calls"]
    for s in exp.get("contains", []):
        assert s in f["text"], (s, f["text"])
    for s in exp.get("not_contains", []):
        assert s not in f["text"], (s, f["text"])
    assert len(f["footnotes"]) >= exp.get("min_footnotes", 0)
    if "proposals" in exp:
        assert sum(e["type"] == "proposal" for e in events) == exp["proposals"]
    # Answers the model wrote must have every number traced to a tool result.
    if f["kind"] == "answer":
        called = {c["name"] for step in case["script"] for c in step.get("tool_calls", [])}
        for note in f["footnotes"]:
            assert note["source"].split(".")[0].split(":")[1] in called, note


def test_at_least_fifteen_questions() -> None:
    assert len(QUESTIONS["cases"]) >= 15


def test_verifier_catches_hallucinated_number_and_footnotes_real_ones() -> None:
    results = {"0:compare_runs": QUESTIONS["sample_results"]["compare_runs"]}
    text = (
        "Double-parking falls by 49.8 ± 11.2 veh-min (95% CI); "
        "legal parking 83.2%; saves ₹4.5 lakh."
    )
    v = verify_text(text, results, question="")
    assert not v.ok and v.unverified == ["₹4.5 lakh"]
    ok = verify_text("Falls by 49.8 ± 11.2; legal 83.2% (95% CI).", results)
    assert ok.ok
    annotated, notes = footnote("Falls by 49.8 ± 11.2; legal 83.2% (95% CI).", ok)
    assert "49.8[^1]" in annotated and "11.2[^2]" in annotated and "83.2%[^3]" in annotated
    assert notes[0]["source"].endswith("dp_minutes_total.diff") or notes[0]["source"].endswith(
        "a_mean"
    )


def test_number_extraction_handles_indian_formats() -> None:
    vals = [
        m.value for m in extract_numbers("₹1,23,456 and −13,592 and 2.5k and 1.2 crore;\n1. item")
    ]
    assert vals == [123456.0, 13592.0, 2500.0, 12000000.0]
    assert extract_numbers("at 06:00 and 17:30") == []


def test_question_numbers_are_exempt_but_rounding_is_bounded() -> None:
    res = {"x": {"v": 49.76}}
    assert verify_text("about 50", res).ok  # whole-number rounding of 49.76 is honest
    assert not verify_text("about 52", res).ok
    assert verify_text("49.8", res).ok and not verify_text("49.6", res).ok
    assert verify_text("We added 30 bays", res, question="add 30 bays").ok


def test_guard_scope_secrets_and_whitelist() -> None:
    assert scope_refusal("what if it rains?") and scope_refusal("A monsoon flood") is not None
    assert scope_refusal("What about the busiest bays on Commercial Street?") is None
    assert contains_secret("token=abcd1234efgh5678") and not contains_secret("add 25 bays at ₹20/h")
    lim = CopilotParams().limits
    assert check_proposal(
        {"name": "x", "policies": [{"type": "static_zones", "params": {"n_bays": 10}}]}, lim
    ).ok
    bad = check_proposal({"name": "x", "params_override": {"demand": 2}}, lim)
    assert not bad.ok and "not a settable" in bad.errors[0]
    cap = check_proposal({"name": "x", "enforcement": {"intensity_scale": 9.0}}, lim)
    assert not cap.ok and "intensity_scale" in cap.errors[0]
    unk = check_proposal(
        {"name": "x", "bay_overrides": [{"bay_id": "nope", "legal_flag": 0}]}, lim, {"a"}
    )
    assert not unk.ok and "unknown bay" in unk.errors[0]
    base = check_proposal({"name": "x", "policies": [{"type": "baseline"}]}, lim)
    assert not base.ok


def test_tool_schemas_only_expose_the_five_tools() -> None:
    names = [t["function"]["name"] for t in tool_schemas(CopilotParams())]
    assert names == [
        "propose_scenario",
        "run_scenario",
        "compare_runs",
        "get_bay_stats",
        "get_pareto_summary",
    ]
    for t in tool_schemas(CopilotParams()):
        assert t["function"]["parameters"]["additionalProperties"] is False


def test_openai_compatible_client_request_and_key_handling() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["auth"], seen["body"] = req.headers["authorization"], json.loads(req.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "t1",
                                    "type": "function",
                                    "function": {"name": "get_pareto_summary", "arguments": "{}"},
                                }
                            ],
                        }
                    }
                ]
            },
        )

    client = OpenAICompatClient(
        api_key="sk-test-not-real-key-123456",
        model="m",
        base_url="https://x.test/v1",
        transport=httpx.MockTransport(handler),
    )
    reply = asyncio.run(
        client.complete([{"role": "user", "content": "hi"}], tool_schemas(CopilotParams()))
    )
    assert reply.tool_calls[0].name == "get_pareto_summary"
    assert seen["auth"] == "Bearer sk-test-not-real-key-123456"
    assert seen["body"]["tool_choice"] == "auto" and "sk-test" not in json.dumps(seen["body"])
    assert client.provider_host == "x.test"


def test_client_errors_hide_provider_body_and_timeouts_map() -> None:
    def err(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad key sk-test-not-real-key-123456"})

    def slow(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=req)

    c = OpenAICompatClient(
        api_key="sk-test-not-real-key-123456", model="m", transport=httpx.MockTransport(err)
    )
    with pytest.raises(LLMError) as ei:
        asyncio.run(c.complete([], None))
    assert "sk-test" not in str(ei.value) and "401" in str(ei.value)
    t = OpenAICompatClient(api_key="k", model="m", transport=httpx.MockTransport(slow))
    with pytest.raises(LLMTimeout):
        asyncio.run(t.complete([], None))


def test_agent_offline_without_model() -> None:
    events = _run(CopilotAgent(None, SampleTools({}), CopilotParams()), "What does a micro-hub do?")
    assert events == [
        {"type": "error", "code": "offline", "message": "The Copilot model is not configured."}
    ]


def test_footnote_points_at_the_closest_value_not_the_first() -> None:
    res = {"co2": {"diff": 0.29}, "dp": {"b_mean": 0.0}}
    v = verify_text("double-parking drops to 0 minutes", res)
    assert v.ok and v.sources[0][1] == "dp.b_mean"
