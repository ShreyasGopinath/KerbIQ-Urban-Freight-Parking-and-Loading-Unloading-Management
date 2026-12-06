"""Tests for SimParams loading and range validation."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from kerbiq.config import (
    DemandParams,
    KerbParams,
    NetworkParams,
    SimParams,
)

PARAMS_PATH = Path(__file__).parent.parent.parent.parent / "config" / "params.yaml"


def test_load_real_params() -> None:
    """params.yaml must load and validate without errors."""
    params = SimParams.load(PARAMS_PATH)
    assert params.network.study_radius_m > 0
    assert 0 <= params.kerb.legal_share <= 1
    assert params.demand.demand_scale > 0


def test_study_radius_too_large() -> None:
    with pytest.raises(ValidationError):
        NetworkParams(
            study_centre_lat=12.98,
            study_centre_lon=77.61,
            study_radius_m=50_000,  # above 5000 limit
        )


def test_bay_length_negative() -> None:
    with pytest.raises(ValidationError):
        KerbParams(bay_length_m=-1.0)


def test_bay_length_too_small() -> None:
    with pytest.raises(ValidationError):
        KerbParams(bay_length_m=0.5)  # below 2 m minimum


def test_demand_scale_zero() -> None:
    with pytest.raises(ValidationError):
        DemandParams(demand_scale=0.0)


def test_demand_scale_too_large() -> None:
    with pytest.raises(ValidationError):
        DemandParams(demand_scale=100.0)


def test_tod_profile_bad_sum() -> None:
    with pytest.raises(ValidationError):
        DemandParams(tod_profiles={"grocery": [0.1, 0.1, 0.1, 0.1]})  # sums to 0.4


def test_vehicle_class_shares_bad_sum() -> None:
    with pytest.raises(ValidationError):
        DemandParams(vehicle_class_shares={"grocery": {"lcv": 0.3, "goods3w": 0.3}})


def test_dwell_clip_order() -> None:
    from kerbiq.config import DwellParams
    with pytest.raises(ValidationError):
        DwellParams(dwell_min_clip_min=100.0, dwell_max_clip_min=10.0)
