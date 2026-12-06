"""Publication-quality matplotlib figures for KerbIQ validation & reporting."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from kerbiq.config import SimParams
from kerbiq.engine.scenario import Scenario
from kerbiq.engine.vehicle import VehicleState
from kerbiq.optimise.runner import SimAssets, load_assets, run_in_memory, top_dp_edges

# Okabe-Ito colour-blind-safe palette
OKABE_ITO = [
    "#0072B2",  # blue
    "#E69F00",  # orange
    "#009E73",  # bluish green
    "#D55E00",  # vermillion
    "#CC79A7",  # reddish purple
    "#56B4E9",  # sky blue
    "#F0E442",  # yellow
    "#333333",  # dark grey
]


def _apply_pub_style() -> None:
    plt.rcParams.update({
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "figure.dpi": 300,
    })


def plot_baseline_diagnostics(
    root: Path,
    assets: SimAssets,
    out_path: Path,
) -> None:
    """2x2 baseline diagnostics: arrivals, utilisation, delay by class, top DP edges."""
    cal_path = root / "config/params.calibrated.yaml"
    params = SimParams.load(cal_path if cal_path.exists() else root / "config/params.yaml")
    sc = Scenario.load(root / "scenarios/baseline.yaml")
    kpis, state = run_in_memory(assets, sc, params, seed=1)

    served = [v for v in state.vehicles.values() if v.state == VehicleState.DEPARTED]
    fig, axes = plt.subplots(2, 2, figsize=(11, 8))

    # (0,0) Arrivals by hour
    hours = [int(v.depart_s // 3600) for v in served]
    h_vals, h_cnts = np.unique(hours, return_counts=True)
    axes[0, 0].bar(h_vals, h_cnts, color=OKABE_ITO[0], width=0.75)
    axes[0, 0].set_title("A. Served Arrivals by Hour")
    axes[0, 0].set_xlabel("Hour of day (h)")
    axes[0, 0].set_ylabel("Deliveries (count)")

    # (0,1) Bay utilisation by hour
    ubh = kpis["utilisation_by_hour"]
    uh = sorted(ubh.keys())
    axes[0, 1].plot(uh, [ubh[h] * 100.0 for h in uh], marker="o", color=OKABE_ITO[2], lw=2)
    axes[0, 1].set_title("B. Legal Bay Utilisation by Hour")
    axes[0, 1].set_xlabel("Hour of day (h)")
    axes[0, 1].set_ylabel("Utilisation (% of capacity)")

    # (1,0) En-route time distribution by class
    classes = sorted({v.cls for v in served})
    by_cls = [
        [max(v.arrive_dest_s - v.depart_s, 0.0) for v in served if v.cls == c]
        for c in classes
    ]
    bp = axes[1, 0].boxplot(by_cls, tick_labels=classes, patch_artist=True)
    for patch, col in zip(bp["boxes"], OKABE_ITO):
        patch.set_facecolor(col)
        patch.set_alpha(0.75)
    axes[1, 0].set_title("C. En-Route Travel Time by Vehicle Class")
    axes[1, 0].set_xlabel("Vehicle class")
    axes[1, 0].set_ylabel("En-route time (s)")

    # (1,1) Top double-parking edges
    top_edges = top_dp_edges(kpis, top_n=8)
    if top_edges:
        labels = [e[0].replace("_", "-")[:16] for e in top_edges][::-1]
        vals = [e[1] for e in top_edges][::-1]
        axes[1, 1].barh(labels, vals, color=OKABE_ITO[3])
    axes[1, 1].set_title("D. Top Double-Parking Edges")
    axes[1, 1].set_xlabel("Double-parking duration (veh-min)")
    axes[1, 1].set_ylabel("Edge ID (u-v-k)")

    fig.suptitle("KerbIQ Calibrated Baseline Diagnostics (Seed 1)", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_scenario_comparison(summary_df: pd.DataFrame, out_path: Path) -> None:
    """2x2 scenario comparison with 95% CI error bars across 20 seeds."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    x = np.arange(len(summary_df))
    labels = summary_df["scenario"].tolist()

    panels = [
        ("compliance_rate", 100.0, "A. Legal-Bay Compliance (%)", "Compliance (%)", OKABE_ITO[2]),
        (
            "dp_minutes_total",
            1.0,
            "B. Total Double-Parking (veh-min)",
            "Double-park (min)",
            OKABE_ITO[3],
        ),
        ("mean_delay_s", 1.0, "C. Mean En-Route Delay (s)", "Delay (s/vehicle)", OKABE_ITO[1]),
        (
            "co2_kg",
            1.0,
            "D. Total Freight Emissions (kg CO2e)",
            "Emissions (kg CO2e)",
            OKABE_ITO[0],
        ),
    ]
    for ax, (col, scale, title, ylabel, color) in zip(axes.flat, panels):
        means = summary_df[f"{col}_mean"].to_numpy() * scale
        cis = summary_df[f"{col}_ci95"].to_numpy() * scale
        ax.bar(x, means, yerr=cis, capsize=3, color=color, alpha=0.88, ecolor="#222222")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=30, ha="right")
        ax.set_title(title)
        ax.set_ylabel(ylabel)

    fig.suptitle(
        "Policy Scenario Comparison (20 Seeds, Mean ± 95% CI)",
        fontsize=13,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_tornado_sensitivity(
    oat_df: pd.DataFrame,
    corr_df: pd.DataFrame,
    out_path: Path,
) -> None:
    """Two-panel sensitivity figure: OAT tornado on compliance & LHS Spearman rank."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))

    params_order = oat_df["parameter"].unique().tolist()
    lows, highs = [], []
    for p in params_order:
        sub = oat_df[oat_df["parameter"] == p]
        lows.append(float(sub.iloc[0]["delta_compliance"]) * 100.0)
        highs.append(float(sub.iloc[1]["delta_compliance"]) * 100.0)

    # Sort by total swing descending
    swings = [abs(hi - lo) for lo, hi in zip(lows, highs)]
    order = np.argsort(swings)
    y = np.arange(len(params_order))

    ax1.barh(y, [lows[i] for i in order], color=OKABE_ITO[5], label="Low level", height=0.55)
    ax1.barh(y, [highs[i] for i in order], color=OKABE_ITO[3], label="High level", height=0.55)
    ax1.axvline(0.0, color="#222222", lw=1.0)
    ax1.set_yticks(y)
    ax1.set_yticklabels([params_order[i] for i in order])
    ax1.set_xlabel("Change in compliance rate (percentage points)")
    ax1.set_title("A. OAT Tornado: Legal-Bay Compliance")
    ax1.legend(frameon=False)

    # Panel B: LHS Spearman rank correlations on DP minutes
    corr_sorted = corr_df.reindex(
        corr_df["spearman_dp_minutes"].abs().sort_values().index
    )
    y2 = np.arange(len(corr_sorted))
    colors = [OKABE_ITO[3] if v > 0 else OKABE_ITO[0] for v in corr_sorted["spearman_dp_minutes"]]
    ax2.barh(y2, corr_sorted["spearman_dp_minutes"], color=colors, height=0.55)
    ax2.axvline(0.0, color="#222222", lw=1.0)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(corr_sorted["parameter"].tolist())
    ax2.set_xlim(-1.05, 1.05)
    ax2.set_xlabel("Spearman rank correlation (ρ) with DP minutes")
    ax2.set_title("B. LHS Global Sensitivity (n=24)")

    fig.suptitle("Parameter Sensitivity Analysis", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_calibration_fit(
    loss_df: pd.DataFrame,
    fit_df: pd.DataFrame,
    out_path: Path,
) -> None:
    """Two-panel calibration figure: Optuna loss convergence + target vs baseline vs calibrated."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))

    # Panel A: Loss history & running best
    trials = loss_df["trial"].to_numpy()
    losses = loss_df["loss"].to_numpy()
    best_so_far = np.minimum.accumulate(losses)
    ax1.scatter(trials, losses, color=OKABE_ITO[5], alpha=0.65, label="Trial loss", s=28)
    ax1.plot(trials, best_so_far, color=OKABE_ITO[0], lw=2.2, label="Best-so-far")
    ax1.set_xlabel("Optuna trial")
    ax1.set_ylabel("Weighted normalised SSE")
    ax1.set_title("A. Calibration Convergence")
    ax1.legend(frameon=False)

    # Panel B: Target vs Baseline vs Calibrated (only rows with finite targets)
    sub = fit_df.dropna(subset=["target"]).reset_index(drop=True)
    x = np.arange(len(sub))
    w = 0.25
    # Normalise each metric to target = 1.0 so both shares and speeds fit cleanly
    t_norm = np.ones(len(sub))
    b_norm = sub["baseline"].to_numpy() / sub["target"].to_numpy()
    c_norm = sub["calibrated"].to_numpy() / sub["target"].to_numpy()

    ax2.bar(x - w, t_norm, width=w, color="#555555", label="Target (1.0)")
    ax2.bar(x, b_norm, width=w, color=OKABE_ITO[1], label="Uncalibrated")
    ax2.bar(x + w, c_norm, width=w, color=OKABE_ITO[2], label="Calibrated")
    ax2.axhline(1.0, color="#222222", ls="--", lw=1.0)
    ax2.set_xticks(x)
    ax2.set_xticklabels(sub["metric"].tolist())
    ax2.set_ylabel("Ratio to calibration target")
    ax2.set_title("B. Target vs. Uncalibrated vs. Calibrated")
    ax2.legend(frameon=False)

    fig.suptitle("Calibration Performance", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def generate_all_figures(root: Path, assets: SimAssets | None = None) -> list[Path]:
    """Generate all 4 validation figures into docs/figures/."""
    _apply_pub_style()
    assets = assets or load_assets(root)
    tables_dir = root / "docs/tables"
    figs_dir = root / "docs/figures"
    figs_dir.mkdir(parents=True, exist_ok=True)

    summary_df = pd.read_csv(tables_dir / "batch_summary.csv")
    oat_df = pd.read_csv(tables_dir / "sensitivity_oat.csv")
    corr_df = pd.read_csv(tables_dir / "sensitivity_lhs.csv")
    loss_df = pd.read_csv(tables_dir / "calibration_loss_history.csv")
    fit_df = pd.read_csv(tables_dir / "calibration_fit.csv")

    p1 = figs_dir / "fig1_baseline_diagnostics.png"
    p2 = figs_dir / "fig2_scenario_comparison.png"
    p3 = figs_dir / "fig3_tornado_sensitivity.png"
    p4 = figs_dir / "fig4_calibration_fit.png"

    plot_baseline_diagnostics(root, assets, p1)
    plot_scenario_comparison(summary_df, p2)
    plot_tornado_sensitivity(oat_df, corr_df, p3)
    plot_calibration_fit(loss_df, fit_df, p4)
    return [p1, p2, p3, p4]


if __name__ == "__main__":
    _root = Path(__file__).resolve().parents[4]
    paths = generate_all_figures(_root)
    for p in paths:
        print(f"Saved figure -> {p}")
