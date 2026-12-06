"""Compare all example scenarios across 5 seeds and print a KPI table.

Usage:
    PYTHONPATH=services/sim services/sim/.venv/bin/python scripts/compare_scenarios.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "services" / "sim"))

import numpy as np

from kerbiq.config import SimParams
from kerbiq.engine.run import run_one
from kerbiq.engine.scenario import Scenario

SCENARIOS = [
    "baseline",
    "static_zones",
    "flex_zones",
    "reservation",
    "dynamic_pricing",
    "offpeak",
    "hub_cargobike",
    "combined_example",
]
SEEDS = [1, 2, 3, 4, 5]


def main() -> None:
    root = Path(__file__).parent.parent
    params = SimParams.load(root / "config/params.yaml")
    graph_path = root / "services/sim/data/processed/network.graphml"
    kerb_path = root / "services/sim/data/processed/kerb_inventory.geojson"
    deliveries_path = root / "services/sim/data/processed/deliveries.parquet"

    rows: list[dict[str, float | str]] = []
    with tempfile.TemporaryDirectory() as tmp:
        for name in SCENARIOS:
            sc = Scenario.load(root / "scenarios" / f"{name}.yaml")
            kpis_list = [
                run_one(
                    sc,
                    params,
                    seed,
                    graph_path,
                    kerb_path,
                    deliveries_path,
                    Path(tmp) / f"{name}_s{seed}",
                )
                for seed in SEEDS
            ]
            rows.append({
                "scenario": name,
                "served": float(np.mean([k["n_vehicles_served"] for k in kpis_list])),
                "compliance": float(np.mean([k["compliance_rate"] for k in kpis_list])),
                "dp_min": float(np.mean([k["dp_minutes_total"] for k in kpis_list])),
                "delay_s": float(np.mean([k["mean_delay_s"] for k in kpis_list])),
                "speed_kmh": float(np.mean([k["corridor_speed_kmh"] for k in kpis_list])),
                "co2_kg": float(np.mean([k["co2_kg"] for k in kpis_list])),
                "rev_inr": float(np.mean([k["revenue_inr"] for k in kpis_list])),
                "fines_inr": float(np.mean([k["fines_inr"] for k in kpis_list])),
            })

    header = (
        f"{'Scenario':<18} {'Served':>6} {'Comp%':>7} {'DP_min':>8} "
        f"{'Delay_s':>8} {'Speed':>7} {'CO2_kg':>8} {'Rev_INR':>9} {'Fines':>8}"
    )
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r['scenario']:<18} {r['served']:>6.1f} {float(r['compliance'])*100:>6.1f}% "
            f"{r['dp_min']:>8.1f} {r['delay_s']:>8.2f} {r['speed_kmh']:>7.2f} "
            f"{r['co2_kg']:>8.1f} {r['rev_inr']:>9.1f} {r['fines_inr']:>8.1f}"
        )


if __name__ == "__main__":
    main()
