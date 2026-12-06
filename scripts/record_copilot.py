"""Record real Copilot conversations for offline replay.

Runs every suggested prompt (apps/web/lib/copilot/suggested.json) against the
LIVE API (which must have KERBIQ_COPILOT_API_KEY / _MODEL set in its own
environment) and saves the streamed events, unmodified, under
apps/web/public/copilot-recordings/. The dock labels them "Recorded response,
not live" with the model name and date. Nothing is written if the live
Copilot is unavailable: recordings are never fabricated.

Usage: python scripts/record_copilot.py [--api http://localhost:8000] [--only id ...]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / "apps/web/lib/copilot/suggested.json"
OUT = ROOT / "apps/web/public/copilot-recordings"


def record(api: str, prompt: dict[str, str], status: dict[str, Any]) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    with httpx.stream(
        "POST", f"{api}/copilot/chat", json={"message": prompt["text"]}, timeout=None
    ) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return {
        "id": prompt["id"],
        "question": prompt["text"],
        "model": status["model"],
        "provider": status["provider"],
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "events": events,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--only", nargs="*", default=None, help="prompt ids to record")
    a = ap.parse_args()
    status = httpx.get(f"{a.api}/copilot/status", timeout=10).json()
    if not status.get("available"):
        print("Live Copilot unavailable: set KERBIQ_COPILOT_API_KEY and KERBIQ_COPILOT_MODEL.")
        return 1
    prompts = [p for p in json.loads(PROMPTS.read_text()) if a.only is None or p["id"] in a.only]
    OUT.mkdir(parents=True, exist_ok=True)
    index_path = OUT / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else {"recordings": []}
    for p in prompts:
        print(f"recording {p['id']} …", flush=True)
        rec = record(a.api, p, status)
        final = next((e for e in rec["events"] if e.get("type") == "final"), None)
        if final is None:
            last = rec["events"][-1] if rec["events"] else "no events"
            print(f"  skipped: no final answer ({last})")
            continue
        (OUT / f"{p['id']}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
        index["recordings"] = [r for r in index["recordings"] if r["id"] != p["id"]] + [
            {k: rec[k] for k in ("id", "question", "model", "recorded_at")}
        ]
        print(f"  {final['kind']}, {len(rec['events'])} events")
    index_path.write_text(json.dumps(index, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
