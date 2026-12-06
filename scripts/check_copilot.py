"""One-request check that the Copilot provider, key and model work (uses ~1 request of quota).

Reads KERBIQ_COPILOT_* from the environment (``make copilot-check`` loads .env).
Sends one tiny tool-calling request and reports whether the model can call tools,
which the Copilot needs. Never prints the key.
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/sim"))

from kerbiq.copilot.llm import LLMError, client_from_env  # noqa: E402

PING_TOOL = {
    "type": "function",
    "function": {
        "name": "get_pareto_summary",
        "description": "Summary of the precomputed Pareto front of policies.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}


async def main() -> int:
    try:
        llm = client_from_env(timeout_s=60, max_tokens=256, temperature=0.0)
    except ValueError as exc:
        print(f"Config error: {exc}")
        return 1
    if llm is None:
        print("Not configured: set KERBIQ_COPILOT_API_KEY and KERBIQ_COPILOT_MODEL in .env")
        return 1
    print(f"Provider: {llm.provider_host}   Model: {llm.model}")
    msgs = [
        {"role": "system", "content": "Use tools to answer."},
        {"role": "user", "content": "Summarise the Pareto front of policies."},
    ]
    t0 = time.monotonic()
    try:
        reply = await llm.complete(msgs, [PING_TOOL])
    except LLMError as exc:
        print(f"FAILED: {exc}")
        return 1
    finally:
        await llm.aclose()
    dt = time.monotonic() - t0
    if reply.tool_calls:
        print(f"OK: model called {reply.tool_calls[0].name} ({dt:.1f}s). The Copilot can use it.")
        return 0
    print(f"Connected ({dt:.1f}s) but the model answered without calling a tool:")
    print(f"  {reply.content[:200]!r}")
    print("It may not support tool calling well; try another model id.")
    return 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
