"""Copilot API contract tests: SSE chat with real tools and a scripted model, status,
rate limiting, key handling and the policy brief."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from kerbiq.api.app import create_app
from kerbiq.config import CopilotParams
from tests.test_copilot import ScriptedLLM

ROOT = Path(__file__).resolve().parents[3]


def _events(resp: Any) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in resp.text.splitlines() if line.startswith("data: ")]


@pytest.fixture(autouse=True)
def _no_provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for k in (
        "KERBIQ_COPILOT_API_KEY",
        "KERBIQ_COPILOT_MODEL",
        "KERBIQ_COPILOT_BASE_URL",
        "KERBIQ_COPILOT_PROVIDER",
    ):
        monkeypatch.delenv(k, raising=False)


def test_status_offline_without_key_and_chat_reports_offline(tmp_path: Path) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        assert c.get("/copilot/status").json() == {
            "available": False,
            "model": None,
            "provider": None,
            "run_seeds": 5,
        }
        ev = _events(c.post("/copilot/chat", json={"message": "What does a micro-hub do?"}))
        assert ev[-1]["type"] == "error" and ev[-1]["code"] == "offline"


def test_status_never_exposes_the_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KERBIQ_COPILOT_API_KEY", "sk-or-test-not-a-real-key-0000")
    monkeypatch.setenv("KERBIQ_COPILOT_MODEL", "some/open-model")
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        r = c.get("/copilot/status")
    assert r.json() == {
        "available": True,
        "model": "some/open-model",
        "provider": "openrouter.ai",
        "run_seeds": 5,
    }
    assert "sk-or-test" not in r.text


def test_chat_proposes_runs_and_streams_with_real_tools(tmp_path: Path) -> None:
    app = create_app(root=ROOT, runs_dir=tmp_path)
    app.state.copilot_params = CopilotParams(default_run_seeds=2)
    app.state.copilot_llm = ScriptedLLM(
        [
            {
                "tool_calls": [
                    {
                        "name": "propose_scenario",
                        "args": {
                            "name": "offpeak_test",
                            "policies": [{"type": "offpeak", "params": {"shift_fraction": 0.2}}],
                        },
                    }
                ]
            },
            {"tool_calls": [{"name": "run_scenario", "args": {"proposal_id": "__PID__"}}]},
            {"text": "## Headline\nThe off-peak run has finished.\n\n## Caveats\nTwo seeds only."},
        ]
    )
    llm = app.state.copilot_llm
    orig = llm.complete

    async def patched(messages: list[dict[str, Any]], tools: Any) -> Any:
        # Feed the real proposal id from the first tool result into the scripted run call.
        for m in messages:
            if m["role"] == "tool" and "proposal_id" in m["content"]:
                pid = json.loads(m["content"])["proposal_id"]
                for step in llm.script:
                    for call in step.get("tool_calls", []):
                        if call["args"].get("proposal_id") == "__PID__":
                            call["args"]["proposal_id"] = pid
        return await orig(messages, tools)

    llm.complete = patched
    with TestClient(app) as c:
        r = c.post("/copilot/chat", json={"message": "Try shifting a fifth of deliveries off-peak"})
        assert r.headers["content-type"].startswith("text/event-stream")
        ev = _events(r)
        kinds = [e["type"] for e in ev]
        assert "proposal" in kinds and kinds[-1] == "final"
        runs = [e for e in ev if e["type"] == "run"]
        assert runs[0]["status"] == "running" and runs[-1]["status"] == "completed"
        assert ev[-1]["kind"] == "answer"
        run_id = runs[-1]["run_id"]
        assert c.get(f"/runs/{run_id}").json()["n_seeds_done"] == 2
        # Brief for the run the copilot made: every KPI cell comes from the run summary.
        md = c.post("/copilot/brief", json={"run_id": run_id}).json()["markdown"]
        summ = c.get(f"/runs/{run_id}/summary").json()["kpis"]
        assert md.startswith("# Policy brief: offpeak test") and "## Limitations" in md
        assert f"{summ['dp_minutes_total']['mean']:,.1f}" in md
        assert c.post("/copilot/brief", json={}).status_code == 422


def test_rate_limit_returns_429(tmp_path: Path) -> None:
    app = create_app(root=ROOT, runs_dir=tmp_path)
    app.state.copilot_params = CopilotParams(rate_limit_requests=2, rate_limit_window_s=60)
    with TestClient(app) as c:
        codes = [
            c.post("/copilot/chat", json={"message": "what if it rains"}).status_code
            for _ in range(3)
        ]
    assert codes == [200, 200, 429]


def test_chat_rejects_oversized_and_empty_messages(tmp_path: Path) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        assert c.post("/copilot/chat", json={"message": ""}).status_code == 422
        assert c.post("/copilot/chat", json={"message": "x" * 2001}).status_code == 422
        t0 = time.monotonic()
        ev = _events(c.post("/copilot/chat", json={"message": "what if it rains"}))
        assert ev[-1]["kind"] == "refusal" and time.monotonic() - t0 < 5


def test_provider_preset_selects_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KERBIQ_COPILOT_API_KEY", "csk-test-not-a-real-key-0000")
    monkeypatch.setenv("KERBIQ_COPILOT_MODEL", "gpt-oss-120b")
    monkeypatch.setenv("KERBIQ_COPILOT_PROVIDER", "cerebras")
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        st = c.get("/copilot/status").json()
    assert st["provider"] == "api.cerebras.ai" and st["model"] == "gpt-oss-120b"


def test_unknown_provider_is_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from kerbiq.copilot.llm import client_from_env

    monkeypatch.setenv("KERBIQ_COPILOT_API_KEY", "k")
    monkeypatch.setenv("KERBIQ_COPILOT_MODEL", "m")
    monkeypatch.setenv("KERBIQ_COPILOT_PROVIDER", "nope")
    with pytest.raises(ValueError, match="cerebras"):
        client_from_env(timeout_s=5, max_tokens=256, temperature=0.2)
