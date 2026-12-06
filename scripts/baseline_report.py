"""Produce four diagnostic plots from a completed KerbIQ run.

Usage:
    python scripts/baseline_report.py --run runs/baseline_s1
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running from repo root without installing the package
sys.path.insert(0, str(Path(__file__).parent.parent / "services" / "sim"))

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True, type=Path, help="Run output directory")
    p.add_argument("--out", type=Path, default=None, help="Plots directory (default: <run>/plots)")
    return p.parse_args()


def plot_arrivals_by_hour(events: pd.DataFrame, out: Path) -> None:
    arrivals = events[events["event"] == 0].copy()  # VEHICLE_DEPART
    arrivals["hour"] = (arrivals["t"] // 3600).astype(int)
    counts = arrivals.groupby("hour").size()
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(counts.index.astype(int), counts.values, color="#00bcd4")
    ax.set_xlabel("Hour of day")
    ax.set_ylabel("Vehicle departures")
    ax.set_title("Arrivals by hour")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)


def plot_bay_occupancy_by_hour(events: pd.DataFrame, out: Path) -> None:
    starts = events[(events["event"] == 4) & (events.get("mode", "").eq("legal"))]
    starts = starts.copy()
    starts["hour"] = (starts["t"] // 3600).astype(int)
    counts = starts.groupby("hour").size()
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(counts.index.astype(int), counts.values, marker="o", color="#4caf50")
    ax.set_xlabel("Hour of day")
    ax.set_ylabel("Legal park starts")
    ax.set_title("Legal bay occupancy (starts) by hour")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)


def plot_dp_minutes_by_edge(events: pd.DataFrame, out: Path) -> None:
    # Infer dwell minutes from paired PARK_START/PARK_END with mode=double
    dp = events[events.get("mode", "").eq("double")].copy()
    if dp.empty:
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.text(0.5, 0.5, "No double-parking events", ha="center", va="center")
        ax.set_axis_off()
        fig.savefig(out, dpi=140)
        plt.close(fig)
        return
    # Group by vehicle, compute duration
    dp = dp.sort_values(["vehicle_id", "t"])
    pairs = dp.groupby("vehicle_id")["t"].agg(["min", "max"])
    pairs["minutes"] = (pairs["max"] - pairs["min"]) / 60.0
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(pairs["minutes"], bins=30, color="#f44336")
    ax.set_xlabel("Double-park duration (minutes per vehicle)")
    ax.set_ylabel("Vehicles")
    ax.set_title(f"Double-parking durations (total: {pairs['minutes'].sum():.0f} min)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)


def plot_delay_distribution(events: pd.DataFrame, out: Path) -> None:
    # Approximate delay as arrive_dest minus depart per vehicle
    deps = events[events["event"] == 0].groupby("vehicle_id")["t"].min().rename("t_dep")
    arrs = events[events["event"] == 4].groupby("vehicle_id")["t"].min().rename("t_arr")
    joined = pd.concat([deps, arrs], axis=1).dropna()
    joined["dwell_s"] = joined["t_arr"] - joined["t_dep"]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(joined["dwell_s"].values, bins=40, color="#ffb300")
    ax.set_xlabel("Depart → park-start duration (s)")
    ax.set_ylabel("Vehicles")
    ax.set_title(f"En-route + search time distribution (n={len(joined)})")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)


def main() -> None:
    args = _parse_args()
    out = args.out or (args.run / "plots")
    out.mkdir(parents=True, exist_ok=True)

    events = pd.read_parquet(args.run / "events.parquet")

    plot_arrivals_by_hour(events, out / "arrivals_by_hour.png")
    plot_bay_occupancy_by_hour(events, out / "bay_occupancy_by_hour.png")
    plot_dp_minutes_by_edge(events, out / "dp_minutes_by_edge.png")
    plot_delay_distribution(events, out / "delay_distribution_by_class.png")

    print(f"Plots saved → {out}")


if __name__ == "__main__":
    main()
