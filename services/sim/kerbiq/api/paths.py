"""Filesystem helpers shared by API routers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

from fastapi import HTTPException, Request
from pydantic import BaseModel

from kerbiq.api.schemas import RunRecord
from kerbiq.api.store import RunStore


def processed_dir(root: Path) -> Path:
    """Directory holding network / kerb / POI / demand artefacts."""
    p = root / "services/sim/data/processed"
    if p.exists():
        return p
    return root / "data/processed"


def resolve_seed_dir(out_dir: Path, seeds: list[int]) -> Path:
    """Single-seed runs write directly to out_dir; batches use seed_<n>/ (first seed shown)."""
    if len(seeds) == 1:
        return out_dir
    return out_dir / f"seed_{seeds[0]}"


def get_store(request: Request) -> RunStore:
    store: RunStore = request.app.state.store
    return store


def get_root(request: Request) -> Path:
    root: Path = request.app.state.root
    return root


def run_record(row: dict[str, Any]) -> RunRecord:
    """Convert a SQLite runs row into the API model."""
    return RunRecord(
        run_id=row["run_id"], scenario_name=row["scenario_name"], status=row["status"],
        seeds=json.loads(row["seeds_json"]), created_at=row["created_at"],
        updated_at=row["updated_at"], error=row["error"],
    )


def run_output_dir(store: RunStore, run_id: str) -> Path:
    """Output directory of a run's (first) seed, or 404."""
    row = store.get_run(run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return resolve_seed_dir(Path(row["out_dir"]), json.loads(row["seeds_json"]))


def require_file(path: Path, detail: str) -> Path:
    if not path.exists():
        raise HTTPException(status_code=404, detail=detail)
    return path


_json_cache: dict[Path, tuple[float, Any]] = {}
_model_cache: dict[tuple[Path, type[BaseModel]], tuple[float, BaseModel]] = {}

M = TypeVar("M", bound=BaseModel)


def load_model_cached(path: Path, model: type[M]) -> M:
    """Parse + validate a JSON file into ``model`` once per modification time."""
    mtime = path.stat().st_mtime
    key = (path, model)
    hit = _model_cache.get(key)
    if hit is not None and hit[0] == mtime and isinstance(hit[1], model):
        return hit[1]
    obj = model.model_validate(load_json_cached(path))
    _model_cache[key] = (mtime, obj)
    return obj


def load_json_cached(path: Path) -> Any:
    """Parse a JSON file once per modification time (large static GeoJSON)."""
    mtime = path.stat().st_mtime
    hit = _json_cache.get(path)
    if hit is not None and hit[0] == mtime:
        return hit[1]
    data = json.loads(path.read_text())
    _json_cache[path] = (mtime, data)
    return data
