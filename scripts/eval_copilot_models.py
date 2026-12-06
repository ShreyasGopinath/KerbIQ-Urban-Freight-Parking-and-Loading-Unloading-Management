"""Compare open-weight models as the Copilot on the acceptance questions (LIVE, costs tokens).

For each model id, every question in services/sim/tests/copilot_questions.yaml
is asked through the real agent, real tools and existing runs (runs/). Scores:
- usable: a verified answer or a clarifying question (not a fallback or an error)
- verified: the model's own text passed the numeric verifier (not a fallback)
- first_try: no propose_scenario repair was needed
- seconds: wall time per question

The scripted expectations in the YAML (some deliberately end in fallbacks) are
not used here; questions decided before the model is called (scope refusals,
secret screening) are skipped because they don't test the model.

Usage (key from the environment only):
  KERBIQ_COPILOT_API_KEY=... python scripts/eval_copilot_models.py \
      --models <model-id> <model-id> ...   (ids from your provider's catalogue)
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/sim"))

from kerbiq.api.store import RunStore  # noqa: E402
from kerbiq.config import SimParams  # noqa: E402
from kerbiq.copilot.agent import CopilotAgent  # noqa: E402
from kerbiq.copilot.llm import DEFAULT_BASE_URL, OpenAICompatClient  # noqa: E402
from kerbiq.copilot.tools import CopilotTools  # noqa: E402

PRE_MODEL = {"refusal", "blocked"}


async def ask(agent: CopilotAgent, q: str) -> dict[str, Any]:
    t0, final, repairs = time.monotonic(), None, 0
    async for ev in agent.answer(q):
        if ev["type"] == "tool" and ev["name"] == "propose_scenario" and ev["status"] == "error":
            repairs += 1
        if ev["type"] in ("final", "error"):
            final = ev
    return {"final": final, "repairs": repairs, "seconds": time.monotonic() - t0}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument(
        "--base-url", default=os.environ.get("KERBIQ_COPILOT_BASE_URL", DEFAULT_BASE_URL)
    )
    a = ap.parse_args()
    key = os.environ.get("KERBIQ_COPILOT_API_KEY", "")
    if not key:
        print("Set KERBIQ_COPILOT_API_KEY in the environment.")
        return 1
    params = SimParams.load(ROOT / "config/params.yaml").copilot
    cases = [
        c
        for c in yaml.safe_load((ROOT / "services/sim/tests/copilot_questions.yaml").read_text())[
            "cases"
        ]
        if c["expect"]["kind"] not in PRE_MODEL
    ]
    store = RunStore(ROOT)
    print(f"{len(cases)} questions per model\n")
    print(f"{'model':40} {'usable':>8} {'verified':>9} {'first_try':>10} {'s/question':>11}")
    for model in a.models:
        llm = OpenAICompatClient(
            api_key=key,
            model=model,
            base_url=a.base_url,
            timeout_s=params.request_timeout_s,
            max_tokens=params.max_tokens,
            temperature=params.temperature,
        )
        agent = CopilotAgent(llm, CopilotTools(store, ROOT, params), params)
        rows = [await ask(agent, c["question"]) for c in cases]
        await llm.aclose()
        ok = sum(
            r["final"] is not None and r["final"].get("kind") in ("answer", "clarification")
            for r in rows
        )
        ver = sum(r["final"] is not None and r["final"].get("kind") == "answer" for r in rows)
        first = sum(r["repairs"] == 0 for r in rows)
        secs = sum(r["seconds"] for r in rows) / len(rows)
        print(
            f"{model:40} {ok:>4}/{len(cases):<3} {ver:>5}/{len(cases):<3} "
            f"{first:>6}/{len(cases):<3} {secs:>11.1f}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
