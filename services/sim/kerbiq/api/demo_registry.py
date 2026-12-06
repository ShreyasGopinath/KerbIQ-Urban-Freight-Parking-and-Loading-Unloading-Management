"""Register the precomputed demo runs found under ``runs/demo`` with the run index.

The run index (SQLite) stores absolute output paths, so a demo snapshot copied
to another machine or a Docker volume must be re-registered where it lands.
This scans the on-disk layout written by scripts/precompute_demo.py:

- ``demo/<scenario>/``                 -> ``demo_<scenario>`` (seed 1 replay)
- ``demo/batches/<scenario>/seed_N/``  -> ``demo_batch_<scenario>`` (seeds found)
- ``demo/pareto/trial_N/``             -> ``demo_pareto_N`` (seed 1 replay)
"""

from __future__ import annotations

import re
from pathlib import Path

from kerbiq.api.store import RunStore

_SKIP = {"batches", "pareto"}


def _is_run(d: Path) -> bool:
    return (d / "kpis.json").exists() or (d / "events.parquet").exists()


def register_demo_runs(store: RunStore, demo_dir: Path) -> int:
    """Register every complete demo run under ``demo_dir``; returns how many."""
    if not demo_dir.is_dir():
        return 0
    n = 0
    for d in sorted(p for p in demo_dir.iterdir() if p.is_dir() and p.name not in _SKIP):
        if _is_run(d):
            store.register_existing_run(f"demo_{d.name}", d.name, [1], d)
            n += 1
    batches = demo_dir / "batches"
    if batches.is_dir():
        for d in sorted(p for p in batches.iterdir() if p.is_dir()):
            seeds = sorted(
                int(m.group(1))
                for s in d.iterdir()
                if (m := re.fullmatch(r"seed_(\d+)", s.name)) and _is_run(s)
            )
            if seeds:
                store.register_existing_run(f"demo_batch_{d.name}", d.name, seeds, d)
                n += 1
    pareto = demo_dir / "pareto"
    if pareto.is_dir():
        for d in sorted(p for p in pareto.iterdir() if p.is_dir()):
            m = re.fullmatch(r"trial_(\d+)", d.name)
            if m and _is_run(d):
                t = m.group(1)
                store.register_existing_run(f"demo_pareto_{t}", f"pareto_trial_{t}", [1], d)
                n += 1
    return n
