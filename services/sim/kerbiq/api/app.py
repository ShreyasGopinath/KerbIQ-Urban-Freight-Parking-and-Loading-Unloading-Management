"""FastAPI application for KerbIQ simulation, replay, and NSGA-II optimisation."""

from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, AsyncIterator

import optuna
import yaml
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi import Path as Path_
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import ValidationError

from kerbiq.api import routes_copilot, routes_geo, routes_insight, routes_lab, routes_replay
from kerbiq.api.auth import AuthMiddleware, auth_from_env
from kerbiq.api.auth import build_router as build_auth_router
from kerbiq.api.demo_registry import register_demo_runs
from kerbiq.api.demo_snapshot import ensure_demo_runs
from kerbiq.api.paths import resolve_seed_dir, run_record
from kerbiq.api.ratelimit import RateLimiter
from kerbiq.api.schemas import (
    SCENARIO_NAME_PATTERN,
    HealthResponse,
    OptimizeCreateRequest,
    OptimizeCreateResponse,
    OptimizeStatusResponse,
    RunCreateRequest,
    RunCreateResponse,
    RunDetailResponse,
    RunKpis,
    RunRecord,
    ScenariosListResponse,
    ScenarioSummary,
    ScenarioValidateRequest,
    ScenarioValidateResponse,
)
from kerbiq.api.store import RunStore
from kerbiq.config import AuthParams, SimParams
from kerbiq.engine.scenario import Scenario, policy_param_schemas


def _default_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _auth_params(root: Path) -> AuthParams:
    path = root / "config/params.yaml"
    return SimParams.load(path).auth if path.exists() else AuthParams()


def _cors_origins() -> list[str]:
    """Local dev origins plus KERBIQ_CORS_ORIGINS (comma-separated, e.g. the Vercel URL)."""
    extra = [o.strip().rstrip("/") for o in os.environ.get("KERBIQ_CORS_ORIGINS", "").split(",")]
    return ["http://localhost:3000", "http://127.0.0.1:3000"] + [o for o in extra if o]


def create_app(
    root: Path | None = None,
    runs_dir: Path | None = None,
) -> FastAPI:
    """Create a configured FastAPI instance."""
    repo_root = root or _default_root()
    store = RunStore(repo_root, runs_dir=runs_dir)
    # Portable demo snapshot: unpack on a fresh clone, then (re)register runs/demo.
    # KERBIQ_UNPACK_DEMO=0 disables unpacking (the test suite uses empty run dirs).
    if os.environ.get("KERBIQ_UNPACK_DEMO", "1") != "0":
        ensure_demo_runs(repo_root, store.runs_dir)
    register_demo_runs(store, store.runs_dir / "demo")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            store.shutdown()

    app = FastAPI(title="KerbIQ", version="0.1.0", lifespan=lifespan)
    # Sign-in (single account from the environment; disabled when not configured).
    auth_params = _auth_params(repo_root)
    auth_cfg = auth_from_env(auth_params.token_ttl_h)
    app.state.auth = auth_cfg
    # Added first = innermost: CORS (added last) still decorates 401 responses.
    app.add_middleware(AuthMiddleware, config=auth_cfg)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.store = store
    app.state.root = repo_root
    app.include_router(
        build_auth_router(
            auth_cfg, RateLimiter(auth_params.login_attempts_per_window, auth_params.login_window_s)
        )
    )
    app.include_router(routes_geo.router)
    app.include_router(routes_replay.router)
    app.include_router(routes_lab.router)
    app.include_router(routes_insight.router)
    app.include_router(routes_copilot.router)

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", version="0.1.0")

    @app.get("/scenarios", response_model=ScenariosListResponse)
    async def list_scenarios() -> ScenariosListResponse:
        sc_dir = repo_root / "scenarios"
        items: list[ScenarioSummary] = []
        if sc_dir.exists():
            for path in sorted(sc_dir.glob("*.yaml")):
                sc = Scenario.load(path)
                pols: list[str] = [str(p.type) for p in sc.policies] if sc.policies else [sc.policy]
                items.append(
                    ScenarioSummary(name=sc.name, description=sc.description, policies=pols)
                )
        return ScenariosListResponse(
            scenarios=items,
            json_schema=Scenario.model_json_schema(),
            policy_schemas=policy_param_schemas(),
        )

    @app.get("/scenarios/{name}")
    async def get_scenario(
        name: Annotated[str, Path_(pattern=SCENARIO_NAME_PATTERN)],
    ) -> dict[str, Any]:
        """Full validated scenario (policies with all parameters resolved)."""
        path = repo_root / "scenarios" / f"{name}.yaml"
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Scenario {name!r} not found")
        return Scenario.load(path).model_dump(mode="json")

    @app.post("/scenarios/validate", response_model=ScenarioValidateResponse)
    async def validate_scenario(req: ScenarioValidateRequest) -> ScenarioValidateResponse:
        try:
            if req.yaml_text is not None:
                raw = yaml.safe_load(req.yaml_text)
                sc = Scenario.model_validate(raw)
            elif req.scenario is not None:
                sc = Scenario.model_validate(req.scenario)
            else:
                return ScenarioValidateResponse(
                    valid=False, errors=["Provide either yaml_text or scenario"]
                )
            return ScenarioValidateResponse(valid=True, scenario=sc.model_dump())
        except (yaml.YAMLError, ValidationError, ValueError) as exc:
            return ScenarioValidateResponse(valid=False, errors=[str(exc)])

    @app.post("/runs", response_model=RunCreateResponse)
    async def create_run(req: RunCreateRequest) -> RunCreateResponse:
        if req.scenario is not None:
            try:
                sc = Scenario.model_validate(req.scenario)
            except ValidationError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        elif req.scenario_yaml is not None:
            try:
                sc = Scenario.model_validate(yaml.safe_load(req.scenario_yaml))
            except (yaml.YAMLError, ValidationError) as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        else:
            sc_path = repo_root / "scenarios" / f"{req.scenario_name}.yaml"
            if not sc_path.exists():
                raise HTTPException(
                    status_code=404, detail=f"Scenario {req.scenario_name!r} not found"
                )
            sc = Scenario.load(sc_path)
        run_id = store.create_run(sc, req.seeds)
        return RunCreateResponse(run_id=run_id, status="queued")

    @app.get("/runs", response_model=list[RunRecord])
    async def list_runs() -> list[RunRecord]:
        return [run_record(r) for r in store.list_runs()]

    @app.get("/runs/{run_id}", response_model=RunDetailResponse)
    async def get_run(run_id: str) -> RunDetailResponse:
        row = store.get_run(run_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Run not found")
        seeds = json.loads(row["seeds_json"])
        out_dir = resolve_seed_dir(Path(row["out_dir"]), seeds)
        card = (
            json.loads((out_dir / "scenario_card.json").read_text())
            if (out_dir / "scenario_card.json").exists()
            else None
        )
        kpis = (
            RunKpis.model_validate_json((out_dir / "kpis.json").read_text())
            if (out_dir / "kpis.json").exists()
            else None
        )
        return RunDetailResponse(
            run_id=row["run_id"],
            scenario_name=row["scenario_name"],
            status=row["status"],
            seeds=seeds,
            scenario_card=card,
            kpis=kpis,
            error=row["error"],
            n_seeds_done=store.seeds_done(run_id),
        )

    @app.websocket("/ws/runs/{run_id}")
    async def ws_run_progress(websocket: WebSocket, run_id: str) -> None:
        await websocket.accept()
        try:
            last_status: tuple[str, int] | None = None
            for _ in range(2400):
                row = store.get_run(run_id)
                if row is None:
                    await websocket.send_json({"error": "Run not found"})
                    break
                done = store.seeds_done(run_id)
                n_seeds = len(json.loads(row["seeds_json"]))
                if (row["status"], done) != last_status:
                    last_status = (row["status"], done)
                    await websocket.send_json(
                        {
                            "run_id": run_id,
                            "status": row["status"],
                            "error": row["error"],
                            "n_seeds_done": done,
                            "n_seeds": n_seeds,
                        }
                    )
                if row["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.25)
        except WebSocketDisconnect:
            return

    @app.post("/optimize", response_model=OptimizeCreateResponse)
    async def create_optimize(req: OptimizeCreateRequest) -> OptimizeCreateResponse:
        opt_id = store.create_optimisation(
            n_trials=req.n_trials,
            n_seeds=req.n_seeds,
            budget_cap_inr=req.budget_cap_inr,
            sampler_seed=req.sampler_seed,
            study_name=req.study_name,
        )
        return OptimizeCreateResponse(opt_id=opt_id, status="running")

    @app.get("/optimize/{opt_id}", response_model=OptimizeStatusResponse)
    async def get_optimize(opt_id: str) -> OptimizeStatusResponse:
        row = store.get_optimisation(opt_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Optimisation not found")
        out_path = Path(row["out_path"])
        storage_path = Path(row["storage_path"])
        pareto: list[dict[str, Any]] = []
        n_done = 0
        if out_path.exists():
            data = json.loads(out_path.read_text())
            pareto = data.get("pareto_front", [])
            n_done = int(data.get("n_trials_total", 0))
        elif storage_path.exists():
            try:
                st = optuna.load_study(
                    study_name=row["study_name"], storage=f"sqlite:///{storage_path}"
                )
                n_done = len(st.trials)
            except Exception:  # noqa: BLE001
                n_done = 0
        return OptimizeStatusResponse(
            opt_id=opt_id,
            status=row["status"],
            n_trials_total=int(row["n_trials"]),
            n_trials_done=n_done,
            pareto_front=pareto,
            error=row["error"],
        )

    @app.websocket("/ws/optimize/{opt_id}")
    async def ws_optimize_progress(websocket: WebSocket, opt_id: str) -> None:
        await websocket.accept()
        try:
            last_key: tuple[str, int] | None = None
            for _ in range(1200):
                row = store.get_optimisation(opt_id)
                if row is None:
                    await websocket.send_json({"error": "Optimisation not found"})
                    break
                n_done = 0
                storage_path = Path(row["storage_path"])
                if storage_path.exists():
                    try:
                        st = optuna.load_study(
                            study_name=row["study_name"], storage=f"sqlite:///{storage_path}"
                        )
                        n_done = len(st.trials)
                    except Exception:  # noqa: BLE001
                        pass
                cur_key = (str(row["status"]), n_done)
                if cur_key != last_key:
                    last_key = cur_key
                    await websocket.send_json(
                        {
                            "opt_id": opt_id,
                            "status": row["status"],
                            "n_trials_done": n_done,
                            "n_trials_total": int(row["n_trials"]),
                        }
                    )
                if row["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.5)
        except WebSocketDisconnect:
            return

    return app
