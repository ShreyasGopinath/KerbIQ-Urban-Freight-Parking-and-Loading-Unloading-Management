"""Snapshot API responses for an offline demo into apps/web/public/demo-bundle/.

Each GET path is saved as <key>.json where key = path with non [A-Za-z0-9._-]
characters replaced by "_" (the web client uses the same rule when the API is
unreachable). Content comes from the real API over the precomputed demo
bundle (`make demo-full`); nothing is synthesised.

Usage: PYTHONPATH=services/sim services/sim/.venv/bin/python scripts/export_demo_bundle.py
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "services" / "sim"))

from fastapi.testclient import TestClient

from kerbiq.api.app import create_app

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps/web/public/demo-bundle"
A, B = "demo_batch_baseline", "demo_batch_combined_example"


def key(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", path.lstrip("/"))


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    paths = [
        "/health", "/network", "/kerb", "/pois", "/study-area", "/scenarios", "/demo", "/economics",
        "/demo/pareto", "/demo/ablation", "/docs/assumptions", "/docs/validation",
        f"/compare?a={A}&b={B}", f"/impact?a={A}&b={B}",
    ]
    with TestClient(create_app(root=ROOT)) as c:
        runs = [r for r in c.get("/runs").json() if r["run_id"].startswith("demo_") and r["status"] == "completed"]
        (OUT / f"{key('/runs')}.json").write_text(json.dumps(runs))
        for s in c.get("/scenarios").json()["scenarios"]:
            paths.append(f"/scenarios/{s['name']}")
        replay = [A, B, "demo_baseline"] + [r["run_id"] for r in runs if r["run_id"].startswith("demo_pareto_")][:2]
        for rid in replay:
            paths += [f"/runs/{rid}", f"/runs/{rid}/summary", f"/runs/{rid}/timeseries", f"/runs/{rid}/edge-speeds",
                      f"/runs/{rid}/bay-occupancy", f"/runs/{rid}/stops", f"/runs/{rid}/trajectories"]
        paths.append(f"/runs/{A}/bays-busiest?limit=12")
        for b in c.get(f"/runs/{A}/bays-busiest", params={"limit": 12}).json()["bays"]:
            paths.append(f"/runs/{A}/bays/{b['bay_id']}/profile")
        size = 0
        for p in paths:
            r = c.get(p)
            if r.status_code != 200:
                raise SystemExit(f"{p}: HTTP {r.status_code} {r.text[:200]}")
            f = OUT / f"{key(p)}.json"
            f.write_bytes(r.content)
            size += len(r.content)
    (OUT / "index.json").write_text(json.dumps({"paths": paths + ["/runs"], "a": A, "b": B}, indent=1))
    print(f"{len(paths) + 1} responses, {size / 1e6:.1f} MB -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
