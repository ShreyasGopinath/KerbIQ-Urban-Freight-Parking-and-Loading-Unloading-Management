"""Templated narratives: the guaranteed-correct fallback and the policy brief.

Every number here is formatted directly from tool or run outputs, so the text
cannot contain an invented figure. Used when the model's own text fails the
numeric verifier twice, when the provider is unavailable, and for the
markdown policy brief (POST /copilot/brief).
"""

from __future__ import annotations

from typing import Any

# KPI key -> (label, unit, multiplier, decimals, lower_is_better)
KPI_LABELS: dict[str, tuple[str, str, float, int, bool]] = {
    "dp_minutes_total": ("Double-parking", "veh-min/day", 1.0, 1, True),
    "compliance_rate": ("Deliveries parked legally", "%", 100.0, 1, False),
    "mean_delay_s": ("Mean delivery delay", "s/vehicle", 1.0, 1, True),
    "veh_hours_lost": ("Vehicle-hours lost", "h/day", 1.0, 2, True),
    "co2_kg": ("CO2e", "kg/day", 1.0, 1, True),
    "equity_gini_dwell": ("Dwell-time inequality (Gini)", "", 1.0, 3, True),
    "revenue_inr": ("Kerb revenue", "INR/day", 1.0, 0, False),
    "fines_inr": ("Fines issued", "INR/day", 1.0, 0, False),
    "corridor_speed_kmh": ("Corridor speed", "km/h", 1.0, 1, False),
}
HEADLINE_KPIS = [
    "dp_minutes_total",
    "compliance_rate",
    "mean_delay_s",
    "co2_kg",
    "equity_gini_dwell",
]

LIMITATIONS = (
    "Simulated weekday 06:00-22:00 for Commercial Street, Shivajinagar only; demand and "
    "several costs are assumptions (docs/ASSUMPTIONS.md); no field count data for validation "
    "yet (docs/VALIDATION.md). Results compare policies; they are not forecasts."
)


def _fmt(key: str, v: float | None, diff: bool = False) -> str:
    if v is None:
        return "n/a"
    _, unit, mult, dec, _ = KPI_LABELS.get(key, (key, "", 1.0, 2, True))
    if unit == "%":
        return f"{v * mult:,.{dec}f}{' pp' if diff else '%'}"
    return f"{v * mult:,.{dec}f}{(' ' + unit) if unit else ''}"


def _diff_sentence(key: str, d: dict[str, Any]) -> str:
    label, _, _, _, lower_better = KPI_LABELS.get(key, (key, "", 1.0, 2, True))
    diff, ci = d.get("diff"), d.get("ci95")
    if diff is None:
        return f"{label}: no difference computed."
    better = (diff < 0) == lower_better and diff != 0
    sig = ci is not None and abs(diff) > ci
    verdict = ("improves" if better else "worsens") if sig else "shows no clear change"
    ci_txt = f" ± {_fmt(key, ci, diff=True)}" if ci is not None else ""
    return (
        f"{label} {verdict}: {_fmt(key, d.get('a_mean'))} → {_fmt(key, d.get('b_mean'))} "
        f"(difference {_fmt(key, diff, diff=True)}{ci_txt}, 95% CI)."
    )


def templated_answer(results: list[tuple[str, dict[str, Any]]]) -> str:
    """Brief in the house format built only from the latest usable tool result."""
    for name, r in reversed(results):
        if "error" in r:
            continue
        if name == "compare_runs":
            keys = [k for k in HEADLINE_KPIS if k in r["kpis"]]
            lines = [_diff_sentence(k, r["kpis"][k]) for k in keys]
            first: dict[str, Any] = next(iter(r["kpis"].values()), {})
            n = first.get("n_seeds", "?")
            return (
                "## Headline\n"
                + lines[0]
                + "\n\n## Findings\n"
                + "\n".join(f"- {x}" for x in lines[1:4])
                + "\n\n## Trade-offs\nRead the KPIs together: improvements in one can cost another."
                + f"\n\n## Caveats\nCompared over {n} common seeds. {LIMITATIONS}\n\n"
                "_Automatic summary: written from the computed results without AI wording._"
            )
        if name == "run_scenario":
            k = r["kpis"]
            lines = [
                f"- {KPI_LABELS[x][0]}: {_fmt(x, k[x]['mean'])}" for x in HEADLINE_KPIS if x in k
            ]
            return (
                f"## Headline\nRun {r['run_id']} ({r['scenario']}) finished over "
                f"{r['n_seeds']} seeds.\n\n"
                "## Findings\n" + "\n".join(lines) + "\n\n## Caveats\nCompare against the baseline "
                f"before drawing conclusions. {LIMITATIONS}\n\n_Automatic summary._"
            )
        if name == "propose_scenario" and r.get("ok"):
            return (
                "## Proposed scenario\n"
                + "\n".join(f"- {s}" for s in r["summary"])
                + "\n\nRun it to see its effects."
            )
        if name == "get_pareto_summary":
            return (
                f"## Pareto front\n{r['n_pareto']} non-dominated policies from "
                f"{r['n_trials']} trials "
                f"({r['n_seeds_per_trial']} seeds each). Open the Pareto Explorer to compare them."
            )
    return (
        "I couldn't produce a verified answer. "
        "Try rephrasing, or run a scenario from the Policy Lab."
    )


def policy_brief(
    card_a: dict[str, Any] | None,
    card_b: dict[str, Any],
    kpis: dict[str, Any],
    compare_mode: bool,
    summary: str | None = None,
) -> str:
    """One-page markdown brief for a run ({key: {mean, ci95}}) or a comparison (CompareKpi)."""
    name_b = str(card_b.get("scenario_name", "scenario")).replace("_", " ")
    title = (
        f"{name_b} compared with {str(card_a.get('scenario_name', 'baseline')).replace('_', ' ')}"
        if compare_mode and card_a
        else name_b
    )
    out = [f"# Policy brief: {title}", ""]
    out += [
        "## Summary",
        summary
        or (
            _diff_sentence("dp_minutes_total", kpis["dp_minutes_total"])
            if compare_mode and "dp_minutes_total" in kpis
            else f"Simulated over {len(card_b.get('seeds', []))} seeds."
        ),
        "",
    ]
    out += ["## Scenario card"]
    for tag, c in ([("A", card_a)] if compare_mode and card_a else []) + [
        ("B" if compare_mode else "Run", card_b)
    ]:
        seeds = c.get("seeds", [])
        out.append(
            f"- **{tag}: {c.get('scenario_name', '?')}**: {c.get('description', '')} "
            f"Seeds {seeds[0] if seeds else '?'}–{seeds[-1] if seeds else '?'} ({len(seeds)}); "
            f"params hash `{str(c.get('config_sha256', 'n/a'))[:12]}`."
        )
        out += [f"  - {s}" for s in c.get("summary", [])[:6]]
    out += ["", "## Key indicators"]
    if compare_mode:
        out += ["| Indicator | A | B | B − A (95% CI) |", "|---|---:|---:|---:|"]
        for k in [x for x in KPI_LABELS if x in kpis]:
            d = kpis[k]
            ci = f" ± {_fmt(k, d.get('ci95'), diff=True)}" if d.get("ci95") is not None else ""
            out.append(
                f"| {KPI_LABELS[k][0]} | {_fmt(k, d['a_mean'])} | {_fmt(k, d['b_mean'])} "
                f"| {_fmt(k, d['diff'], diff=True)}{ci} |"
            )
    else:
        out += ["| Indicator | Mean (95% CI) |", "|---|---:|"]
        for k in [x for x in KPI_LABELS if x in kpis]:
            d = kpis[k]
            ci = f" ± {_fmt(k, d.get('ci95'))}" if d.get("ci95") is not None else ""
            out.append(f"| {KPI_LABELS[k][0]} | {_fmt(k, d['mean'])}{ci} |")
    out += ["", "## Limitations", LIMITATIONS, ""]
    return "\n".join(out)
