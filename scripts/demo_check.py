"""Verify the demo is complete and starts.

1. Assets: every file the demo needs exists (model inputs, scenarios, demo snapshot, demo script,
   offline tiles, licences, figures).
2. API boot (in-process, no network): a fresh copy of the API unpacks the demo snapshot into a temp
   runs/ dir and serves runs, comparison, impact, Pareto and replay payloads.
3. Running app: the API and web app answer on their ports. With --start, runs `docker compose up -d`
   first and waits for both.

Usage: python scripts/demo_check.py [--start] [--api http://localhost:8000] [--web http://localhost:3000]
Exit code 0 only if every check passes.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/sim"))

ASSETS = [
    "config/params.yaml",
    "config/params.calibrated.yaml",
    "services/sim/data/processed/network.graphml",
    "services/sim/data/processed/kerb_inventory.geojson",
    "services/sim/data/processed/deliveries.parquet",
    "services/sim/data/processed/pois.parquet",
    "demo/kerbiq-demo-runs.tar.xz",
    "apps/web/public/demo/script.json",
    "apps/web/public/offline/tiles",
    "apps/web/lib/about/licenses.json",
    "apps/web/lib/copilot/suggested.json",
    "docs/ASSUMPTIONS.md",
    "docs/VALIDATION.md",
    "docker-compose.yml",
    "services/sim/Dockerfile",
    "apps/web/Dockerfile",
] + [
    f"scenarios/{s}.yaml"
    for s in (
        "baseline",
        "static_zones",
        "flex_zones",
        "reservation",
        "dynamic_pricing",
        "offpeak",
        "hub_cargobike",
        "combined_example",
    )
]

results: list[tuple[bool, str]] = []


def check(ok: bool, msg: str) -> bool:
    results.append((ok, msg))
    print(f"  {'PASS' if ok else 'FAIL'}  {msg}")
    return ok


def assets() -> None:
    print("1. Assets")
    for a in ASSETS:
        p = ROOT / a
        check(
            p.exists()
            and (p.is_dir() and any(p.iterdir()) or p.is_file() and p.stat().st_size > 0),
            a,
        )
    figs = list((ROOT / "docs/figures").glob("*.png"))
    check(len(figs) >= 4, f"docs/figures: {len(figs)} figures")


def api_boot() -> None:
    print("2. API boot from the demo snapshot (in-process)")
    from fastapi.testclient import TestClient

    from kerbiq.api.app import create_app

    with (
        tempfile.TemporaryDirectory() as td,
        TestClient(create_app(root=ROOT, runs_dir=Path(td))) as c,
    ):
        runs = c.get("/runs").json()
        ids = {r["run_id"] for r in runs}
        check(
            len([i for i in ids if i.startswith("demo_")]) >= 12, f"{len(ids)} demo runs registered"
        )
        for rid in ("demo_baseline", "demo_batch_baseline", "demo_batch_combined_example"):
            check(rid in ids, f"run {rid}")
        r = c.get(
            "/compare", params={"a": "demo_batch_baseline", "b": "demo_batch_combined_example"}
        )
        check(
            r.status_code == 200 and "dp_minutes_total" in r.json()["kpis"],
            "/compare (20 paired seeds)",
        )
        r = c.get(
            "/impact", params={"a": "demo_batch_baseline", "b": "demo_batch_combined_example"}
        )
        check(r.status_code == 200, "/impact")
        r = c.get("/demo/pareto")
        check(r.status_code == 200 and r.json()["n_trials"] > 0, "/demo/pareto")
        check(c.get("/demo/ablation").status_code == 200, "/demo/ablation")
        r = c.get("/runs/demo_baseline/trajectories")
        check(
            r.status_code == 200 and len(r.content) < 15e6,
            f"trajectories {len(r.content) / 1e3:.0f} KB (< 15 MB)",
        )
        check(
            c.get("/network").status_code == 200 and c.get("/kerb").status_code == 200,
            "/network, /kerb",
        )
        check(c.get("/copilot/status").status_code == 200, "/copilot/status")


def _get(url: str, timeout: float = 5) -> int:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (localhost URLs only)
            return int(r.status)
    except Exception:  # noqa: BLE001
        return 0


def running(api: str, web: str, start: bool) -> None:
    print("3. Running app")
    if start:
        print("  starting: docker compose up -d --build …")
        subprocess.run(["docker", "compose", "up", "-d", "--build"], cwd=ROOT, check=False)
    deadline = time.time() + (300 if start else 5)
    while time.time() < deadline and (_get(f"{api}/health") != 200 or _get(web) != 200):
        time.sleep(3)
    check(_get(f"{api}/health") == 200, f"API {api}/health")
    try:
        demo = json.load(urllib.request.urlopen(f"{api}/demo", timeout=10))  # noqa: S310
        check(len(demo.get("runs", demo)) > 0, "API serves demo runs")
    except Exception:  # noqa: BLE001
        check(False, "API serves demo runs")
    for path in ("/", "/lab", "/compare", "/pareto", "/report", "/demo", "/about"):
        check(_get(web + path, timeout=60) == 200, f"web {path}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify KerbIQ demo assets and startup")
    ap.add_argument("--start", action="store_true", help="docker compose up -d --build first")
    ap.add_argument("--skip-running", action="store_true", help="only assets + in-process API")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--web", default="http://localhost:3000")
    a = ap.parse_args()
    assets()
    api_boot()
    if not a.skip_running:
        running(a.api, a.web, a.start)
    failed = [m for ok, m in results if not ok]
    print(
        f"\n{len(results) - len(failed)}/{len(results)} checks passed"
        + (f"; failed: {failed}" if failed else "")
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
