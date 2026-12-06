"""Copilot tools: schemas shown to the model and their read-only implementations.

The model can only call these five functions. None can edit code, config or
files: ``run_scenario`` queues a simulation through the normal run store (the
engine writes its usual outputs under runs/), the rest read existing outputs.
Results are trimmed to the fields a narrative needs; they are also the only
numbers the narrative verifier accepts.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kerbiq.api.paths import load_json_cached, processed_dir
from kerbiq.api.routes_insight import bay_profile, busiest_bays
from kerbiq.api.routes_lab import compare, demo_pareto, run_summary
from kerbiq.api.store import RunStore
from kerbiq.config import CopilotParams
from kerbiq.engine.scenario import Scenario, describe_scenario, policy_param_schemas

from .guard import check_proposal

log = logging.getLogger("kerbiq.copilot")
ProgressFn = Callable[[dict[str, Any]], Awaitable[None]]
POLICY_TYPES = [
    "static_zones",
    "flex_zones",
    "reservation",
    "dynamic_pricing",
    "offpeak",
    "micro_hub",
]
PRESETS = [
    "baseline",
    "static_zones",
    "flex_zones",
    "reservation",
    "dynamic_pricing",
    "offpeak",
    "hub_cargobike",
    "combined_example",
]


def _policy_catalogue(p: CopilotParams) -> str:
    """Human-readable list of settable policy parameters with ranges (for the tool description)."""
    lines = []
    for name, sch in policy_param_schemas().items():
        if name not in POLICY_TYPES:
            continue
        parts = []
        for k, d in sch.get("properties", {}).items():
            rng = ""
            if "minimum" in d or "maximum" in d:
                rng = f" [{d.get('minimum', '')}..{d.get('maximum', '')}]"
            if "enum" in d:
                rng = f" one of {d['enum']}"
            parts.append(f"{k}{rng}")
        lines.append(f"- {name}: {', '.join(parts)}")
    lim = p.limits
    lines.append(
        f"Copilot caps: <= {lim.max_bays_per_policy} bays per policy, prices <= INR "
        f"{lim.max_price_inr_per_hr:g}/h, fines <= INR {lim.max_fine_inr:g}, fees <= INR "
        f"{lim.max_fee_inr:g}, enforcement intensity_scale <= {lim.max_enforcement_intensity:g}, "
        f"n_patrol_units <= {lim.max_patrol_units}. Times are seconds after midnight."
    )
    return "\n".join(lines)


def tool_schemas(p: CopilotParams) -> list[dict[str, Any]]:
    """OpenAI-compatible function definitions."""

    def fn(name: str, desc: str, props: dict[str, Any], req: list[str]) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": desc,
                "parameters": {
                    "type": "object",
                    "properties": props,
                    "required": req,
                    "additionalProperties": False,
                },
            },
        }

    enforcement = {
        "type": "object",
        "properties": {
            "intensity_scale": {"type": "number", "minimum": 0},
            "fine_amount_inr": {"type": "number", "minimum": 0},
            "n_patrol_units": {"type": "integer", "minimum": 0},
            "detection_radius_m": {"type": "number", "minimum": 0},
            "force_depart_on_fine": {"type": "boolean"},
        },
        "additionalProperties": False,
    }
    bay_override = {
        "type": "object",
        "properties": {
            "bay_id": {"type": "string"},
            "legal_flag": {"type": "integer", "enum": [0, 1]},
            "price_per_hour": {"type": "number", "minimum": 0},
        },
        "required": ["bay_id"],
        "additionalProperties": False,
    }
    return [
        fn(
            "propose_scenario",
            "Propose a scenario (the ONLY way to suggest one). "
            "It is validated; on errors fix them once. "
            "Settable policies and parameters:\n" + _policy_catalogue(p),
            {
                "name": {"type": "string", "description": "snake_case, <= 48 chars"},
                "description": {"type": "string"},
                "policies": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string", "enum": POLICY_TYPES},
                            "params": {"type": "object"},
                        },
                        "required": ["type"],
                        "additionalProperties": False,
                    },
                },
                "enforcement": enforcement,
                "bay_overrides": {"type": "array", "items": bay_override},
                "rationale": {
                    "type": "string",
                    "description": "One sentence: how this answers the user",
                },
            },
            ["name", "policies"],
        ),
        fn(
            "run_scenario",
            f"Simulate a proposal (by proposal_id) or a preset ({', '.join(PRESETS)}) over "
            f"{p.default_run_seeds} seeds; returns the run_id and KPI means with 95% CIs.",
            {"proposal_id": {"type": "string"}, "preset": {"type": "string", "enum": PRESETS}},
            [],
        ),
        fn(
            "compare_runs",
            "Per-KPI differences b - a with 95% CI and p-value (paired over common seeds).",
            {"a": {"type": "string"}, "b": {"type": "string"}},
            ["a", "b"],
        ),
        fn(
            "get_bay_stats",
            "Per-day usage of one kerb bay in a run, or the busiest bays if bay_id is omitted.",
            {"run_id": {"type": "string"}, "bay_id": {"type": "string"}},
            ["run_id"],
        ),
        fn(
            "get_pareto_summary",
            "Summary of the precomputed NSGA-II Pareto front of policies.",
            {},
            [],
        ),
    ]


class CopilotTools:
    """Executes tool calls against the run store and precomputed outputs."""

    def __init__(
        self, store: RunStore, root: Path, params: CopilotParams, cache_size: int = 200
    ) -> None:
        self.store, self.root, self.params = store, root, params
        self.proposals: OrderedDict[str, Scenario] = OrderedDict()
        self._cache_size = cache_size
        self._bays: set[str] | None = None

    def known_bays(self) -> set[str] | None:
        if self._bays is None:
            path = processed_dir(self.root) / "kerb_inventory.geojson"
            if not path.exists():
                return None
            self._bays = {f["properties"]["bay_id"] for f in load_json_cached(path)["features"]}
        return self._bays

    def available_runs(self) -> list[str]:
        """Completed multi-seed demo batches the model may cite directly."""
        rows = self.store.list_runs()
        return sorted(
            r["run_id"]
            for r in rows
            if str(r["run_id"]).startswith("demo_batch_") and r.get("status") == "completed"
        )

    async def call(self, name: str, args: dict[str, Any], progress: ProgressFn) -> dict[str, Any]:
        handler = getattr(self, f"_t_{name}", None)
        if handler is None:
            return {"error": f"unknown tool {name!r}"}
        try:
            result: dict[str, Any] = await handler(args, progress)
            return result
        except HTTPException as exc:
            return {"error": str(exc.detail)}
        except Exception as exc:  # noqa: BLE001 — a failing tool must not end the conversation
            log.warning("copilot tool %s failed: %s", name, type(exc).__name__)
            return {"error": f"{name} failed internally ({type(exc).__name__}); try another way"}

    async def _t_propose_scenario(
        self, args: dict[str, Any], progress: ProgressFn
    ) -> dict[str, Any]:
        chk = check_proposal(args, self.params.limits, self.known_bays())
        if not chk.ok or chk.scenario is None:
            return {"ok": False, "errors": chk.errors}
        pid = uuid.uuid4().hex[:12]
        self.proposals[pid] = chk.scenario
        while len(self.proposals) > self._cache_size:
            self.proposals.popitem(last=False)
        out = {
            "ok": True,
            "proposal_id": pid,
            "summary": describe_scenario(chk.scenario),
            "scenario": chk.scenario.model_dump(mode="json"),
        }
        await progress({"type": "proposal", **out})
        return out

    async def _t_run_scenario(self, args: dict[str, Any], progress: ProgressFn) -> dict[str, Any]:
        if args.get("proposal_id"):
            sc = self.proposals.get(str(args["proposal_id"]))
            if sc is None:
                return {"error": "unknown proposal_id; propose the scenario again"}
        elif args.get("preset") in PRESETS:
            sc = Scenario.load(self.root / "scenarios" / f"{args['preset']}.yaml")
        else:
            return {"error": "give a proposal_id or a preset name"}
        seeds = list(range(1, self.params.default_run_seeds + 1))
        run_id = self.store.create_run(sc, seeds)
        await progress({"type": "run", "run_id": run_id, "status": "running", "seeds": len(seeds)})
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        while True:
            row = self.store.get_run(run_id) or {}
            if row.get("status") in ("completed", "failed"):
                break
            if loop.time() - t0 > self.params.run_timeout_s:
                return {
                    "error": f"run {run_id} still running after {self.params.run_timeout_s:g} s",
                    "run_id": run_id,
                }
            await asyncio.sleep(1.0)
        await progress({"type": "run", "run_id": run_id, "status": row["status"]})
        if row["status"] == "failed":
            return {"error": f"run {run_id} failed", "run_id": run_id}
        return await self._summary(run_id)

    async def _summary(self, run_id: str) -> dict[str, Any]:
        s = await run_summary(run_id, self.store)
        return {
            "run_id": run_id,
            "scenario": s.scenario_name,
            "n_seeds": s.n_seeds_done,
            "kpis": {k: {"mean": v.mean, "ci95": v.ci95} for k, v in s.kpis.items()},
        }

    async def _t_compare_runs(self, args: dict[str, Any], progress: ProgressFn) -> dict[str, Any]:
        r = await compare(self.store, str(args.get("a", "")), str(args.get("b", "")))
        return {
            "a": r.a,
            "b": r.b,
            "kpis": {
                k: {
                    "a_mean": v.a_mean,
                    "b_mean": v.b_mean,
                    "diff": v.diff,
                    "ci95": v.ci95,
                    "p_value": v.p_value,
                    "n_seeds": v.n,
                }
                for k, v in r.kpis.items()
            },
        }

    async def _t_get_bay_stats(self, args: dict[str, Any], progress: ProgressFn) -> dict[str, Any]:
        run_id = str(args.get("run_id", ""))
        if not args.get("bay_id"):
            b = await busiest_bays(run_id, self.store, limit=5)
            return {
                "run_id": run_id,
                "n_seeds": b.n_seeds,
                "busiest": [x.model_dump() for x in b.bays],
            }
        p = await bay_profile(run_id, str(args["bay_id"]), self.store, self.root)
        return {
            "run_id": run_id,
            "bay_id": p.bay_id,
            "legal": p.legal,
            "capacity": p.capacity,
            "n_seeds": len(p.seeds),
            "class_minutes_per_day": p.class_minutes,
            "class_stops_per_day": p.class_stops,
            "illegal_minutes_on_link_per_day": p.illegal_minutes,
            "revenue_inr_per_day": p.revenue_inr,
        }

    async def _t_get_pareto_summary(
        self, args: dict[str, Any], progress: ProgressFn
    ) -> dict[str, Any]:
        r = await demo_pareto(self.root, self.store)
        front = [t for t in r.trials if t.pareto and t.feasible]
        if not front:
            return {"error": "no Pareto front precomputed"}
        objs = list(front[0].objectives)
        ranges = {
            o: {
                "min": min(t.objectives[o] for t in front),
                "max": max(t.objectives[o] for t in front),
            }
            for o in objs
        }

        def pick(key: str) -> dict[str, Any]:
            t = min(front, key=lambda x: x.objectives[key])
            return {
                "trial": t.trial,
                "objectives": t.objectives,
                "total_cost_inr": t.total_cost_inr,
                "params": json.loads(json.dumps(t.params)),
            }

        return {
            "n_trials": r.n_trials,
            "n_pareto": len(front),
            "n_seeds_per_trial": r.n_seeds,
            "budget_cap_inr": r.budget_cap_inr,
            "objective_ranges": ranges,
            "examples": {f"lowest_{o}": pick(o) for o in objs[:5]},
        }
