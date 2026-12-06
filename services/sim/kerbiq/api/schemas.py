"""Pydantic v2 API request and response schemas for KerbIQ."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"


class ScenarioSummary(BaseModel):
    name: str
    description: str = ""
    policies: list[str] = Field(default_factory=list)


class ScenariosListResponse(BaseModel):
    scenarios: list[ScenarioSummary]
    json_schema: dict[str, Any]
    policy_schemas: dict[str, dict[str, Any]] = Field(
        default_factory=dict, description="JSON schema of each policy's params, by policy type",
    )


class ScenarioValidateRequest(BaseModel):
    yaml_text: str | None = None
    scenario: dict[str, Any] | None = None


class ScenarioValidateResponse(BaseModel):
    valid: bool
    scenario: dict[str, Any] | None = None
    errors: list[str] = Field(default_factory=list)


# Scenario names map to files in scenarios/; restrict them so a name can never
# address a path outside that directory.
SCENARIO_NAME_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


class RunCreateRequest(BaseModel):
    scenario_name: str = Field(default="baseline", pattern=SCENARIO_NAME_PATTERN)
    scenario_yaml: str | None = None
    scenario: dict[str, Any] | None = Field(default=None, description="Scenario as JSON (builder)")
    seeds: list[int] = Field(default_factory=lambda: [1], min_length=1, max_length=20)


class RunCreateResponse(BaseModel):
    run_id: str
    status: Literal["queued", "running", "completed", "failed"]


class RunRecord(BaseModel):
    run_id: str
    scenario_name: str
    status: Literal["queued", "running", "completed", "failed"]
    seeds: list[int]
    created_at: str
    updated_at: str
    error: str | None = None


class RunDetailResponse(BaseModel):
    run_id: str
    scenario_name: str
    status: Literal["queued", "running", "completed", "failed"]
    seeds: list[int]
    scenario_card: dict[str, Any] | None = None
    kpis: RunKpis | None = None
    error: str | None = None
    n_seeds_done: int = 0


class CompactVehicleTrajectory(BaseModel):
    """One vehicle's path: points at edge entries and at arrival (state per point).

    ``x``/``y`` are EPSG:32643 metres; ``lon``/``lat`` the same points in WGS84.
    ``state`` follows engine.vehicle.VehicleState (1 en route, 2 searching).
    """

    vehicle_id: int
    vehicle_class: str
    poi_id: str
    t_s: list[float]
    x: list[float]
    y: list[float]
    lon: list[float]
    lat: list[float]
    state: list[int]


class TrajectoriesResponse(BaseModel):
    run_id: str
    n_vehicles: int
    vehicles: list[CompactVehicleTrajectory]


class BayOccupancyResponse(BaseModel):
    run_id: str
    bay_id: str
    series: list[dict[str, Any]]


class OptimizeCreateRequest(BaseModel):
    n_trials: int = Field(default=60, ge=5, le=500)
    n_seeds: int = Field(default=3, ge=3, le=10)
    budget_cap_inr: float = Field(default=15000.0, gt=0.0)
    sampler_seed: int = 42
    study_name: str | None = None


class OptimizeCreateResponse(BaseModel):
    opt_id: str
    status: Literal["queued", "running", "completed", "failed"]


class OptimizeStatusResponse(BaseModel):
    opt_id: str
    status: Literal["queued", "running", "completed", "failed"]
    n_trials_total: int
    n_trials_done: int
    pareto_front: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None


# ── Typed geo + replay payloads (for generated frontend types) ───────────────


class LineStringGeometry(BaseModel):
    type: Literal["LineString"]
    coordinates: list[list[float]]


class MultiLineStringGeometry(BaseModel):
    type: Literal["MultiLineString"]
    coordinates: list[list[list[float]]]


class PointGeometry(BaseModel):
    type: Literal["Point"]
    coordinates: list[float]


class EdgeProperties(BaseModel):
    """Road link attributes (OSMnx edge keyed by u, v, key)."""

    u: int
    v: int
    key: int
    highway: str | list[str]
    length: float = Field(description="Edge length, metres")
    speed_kmh: float = Field(description="Free-flow speed, km/h")
    lanes_int: int
    capacity_veh_h: float = Field(description="Base capacity, veh/h")
    oneway: bool


class EdgeFeature(BaseModel):
    type: Literal["Feature"]
    properties: EdgeProperties
    geometry: LineStringGeometry


class NetworkResponse(BaseModel):
    type: Literal["FeatureCollection"]
    features: list[EdgeFeature]


class BayProperties(BaseModel):
    """Kerb bay attributes. ``cap_<class>`` = max simultaneous vehicles of that class."""

    bay_id: str
    edge_u: int
    edge_v: int
    edge_key: int
    side: str
    length_m: float
    legal_flag: int = Field(description="1 = legal loading kerb, 0 = no-stopping kerb")
    allowed_classes: list[str]
    schedule: str
    price_per_hour: float = Field(description="INR per hour")
    cap_handcart: int = 0
    cap_cargobike: int = 0
    cap_goods3w: int = 0
    cap_lcv: int = 0
    cap_mcv: int = 0


class BayFeature(BaseModel):
    type: Literal["Feature"]
    properties: BayProperties
    geometry: LineStringGeometry | MultiLineStringGeometry


class KerbResponse(BaseModel):
    type: Literal["FeatureCollection"]
    features: list[BayFeature]
    scenario_policy: str | list[str] | None = None


class PoiProperties(BaseModel):
    poi_id: str
    name: str
    category: str
    delivery_rate_per_day: float = Field(description="Expected deliveries per day (demand model)")


class PoiFeature(BaseModel):
    type: Literal["Feature"]
    properties: PoiProperties
    geometry: PointGeometry


class PoisResponse(BaseModel):
    type: Literal["FeatureCollection"]
    features: list[PoiFeature]


class DemoBundleResponse(BaseModel):
    """Precomputed demo runs (``scripts/precompute_demo.py``)."""

    available: bool
    default_run_id: str | None = None
    runs: list[RunRecord] = Field(default_factory=list)


class TimeseriesBin(BaseModel):
    bin_start_s: float
    arrivals: int
    park_starts: int
    dp_count_mean: float = Field(description="Mean double-parked vehicles in bin")
    bay_util_mean: float = Field(description="Legal bay utilisation, fraction of capacity")
    corridor_speed_kmh: float
    veh_hours_lost: float | None = Field(default=None, description="Delay incurred in bin, veh-h")
    co2_kg: float | None = Field(default=None, description="CO2 emitted in bin, kg")
    fines_inr: float | None = Field(default=None, description="Fines issued in bin, INR")


class TimeseriesResponse(BaseModel):
    run_id: str
    bin_s: float
    bins: list[TimeseriesBin]


class EdgeSpeedSeries(BaseModel):
    u: int
    v: int
    key: int
    ratio: list[float | None] = Field(description="Free-flow / BPR travel time per bin")
    flow: list[float | None] | None = Field(
        default=None,
        description="Modelled flow per bin, veh/h (background + simulated); None for older runs",
    )


class EdgeSpeedsResponse(BaseModel):
    run_id: str
    bin_start_s: list[float]
    bin_s: float
    edges: list[EdgeSpeedSeries]


class BayOccupancyIntervals(BaseModel):
    """Columnar legal-bay occupancy intervals: row i = one vehicle in one bay."""

    run_id: str
    sim_start_s: float
    sim_end_s: float
    bay_id: list[str]
    vehicle_id: list[int]
    t_start: list[float]
    t_end: list[float]


class StopsResponse(BaseModel):
    """Columnar kerbside stops of a run; row i = one vehicle stopped once."""

    run_id: str
    vehicle_id: list[int]
    vehicle_class: list[str]
    mode: list[Literal["legal", "double", "footpath"]]
    t_start: list[float]
    t_end: list[float]
    lon: list[float]
    lat: list[float]
    n_unlocated: int = Field(description="Stops without a recorded location (omitted)")


class StudyAreaResponse(BaseModel):
    """Study-area definition used to extract the network (config/params.yaml)."""

    centre_lon: float
    centre_lat: float
    radius_m: float


class RunKpis(BaseModel):
    """Run-level KPIs (``kpis.json``). Fields absent in older runs are None."""

    model_config = {"extra": "allow"}

    co2_kg: float
    compliance_rate: float
    corridor_speed_kmh: float
    corridor_speed_by_hour: dict[str, float]
    dp_minutes_total: float
    dp_minutes_by_edge: dict[str, float]
    equity_gini_dwell: float
    fines_inr: float
    mean_delay_s: float
    mean_search_s: float
    median_search_s: float
    mean_utilisation: float
    utilisation_by_hour: dict[str, float]
    n_vehicles_scheduled: int
    n_vehicles_served: int
    n_vehicles_in_window: int | None = Field(
        default=None,
        description="Deliveries dispatched inside the simulated window (runs from 2026-12-01)",
    )
    revenue_inr: float
    veh_hours_lost: float
    overstay_penalties_inr: float | None = None
    hub_cost_inr: float | None = None


class KpiStat(BaseModel):
    mean: float
    sd: float | None = None
    ci95: float | None = Field(default=None, description="Half-width of the 95% CI of the mean (t)")
    n: int


class RunSummaryResponse(BaseModel):
    """KPIs of a run aggregated over its completed seeds."""

    run_id: str
    scenario_name: str
    status: Literal["queued", "running", "completed", "failed"]
    seeds: list[int]
    n_seeds_done: int
    scenario_card: dict[str, Any] | None = None
    kpis: dict[str, KpiStat]


class CompareKpi(BaseModel):
    a_mean: float
    b_mean: float
    diff: float = Field(description="b - a")
    ci95: float | None = Field(default=None, description="Half-width of the 95% CI of the diff")
    p_value: float | None = None
    n: int
    method: Literal["paired", "welch", "single"]


class CompareResponse(BaseModel):
    a: str
    b: str
    kpis: dict[str, CompareKpi]


class EconomicsResponse(BaseModel):
    """Inputs to the cost-of-inaction counter (config/params.yaml economics)."""

    driver_vot_inr_per_hr: float
    fuel_price_inr_per_l: float
    co2_kg_per_litre_fuel: float


class ParetoTrial(BaseModel):
    trial: int
    pareto: bool
    feasible: bool
    objectives: dict[str, float]
    revenue_inr: float | None = None
    compliance_rate: float
    total_cost_inr: float
    params: dict[str, Any]
    scenario_yaml: str
    replay_run_id: str | None = None


class ParetoResponse(BaseModel):
    study_name: str
    n_trials: int
    n_seeds: int
    budget_cap_inr: float
    trials: list[ParetoTrial] = Field(description="All completed trials in the order they ran")


class AblationSubset(BaseModel):
    members: list[str]
    means: dict[str, float]


class AblationResponse(BaseModel):
    scenario: str
    components: list[str]
    kpis: list[str]
    seeds: list[int]
    subsets: list[AblationSubset]
    shapley: dict[str, dict[str, float]] = Field(description="kpi -> component -> contribution")
    baseline: dict[str, float]
    full: dict[str, float]


class BayStop(BaseModel):
    t_start: float
    t_end: float
    vehicle_class: str
    price_per_hour: float | None = None


class BayProfileResponse(BaseModel):
    """One bay across a run's seeds (seed = one simulated day)."""

    run_id: str
    bay_id: str
    legal: bool
    length_m: float
    capacity: int = Field(description="Max vehicles at once (largest single-class capacity)")
    edge: list[int] = Field(description="Street link (u, v, key) the bay is on")
    seeds: list[int]
    timeline: list[BayStop] = Field(description="Stops in this bay on the first seed (the replay)")
    class_minutes: dict[str, float] = Field(
        description="Occupied minutes by vehicle class, mean per day",
    )
    class_stops: dict[str, float] = Field(description="Stops by vehicle class, mean per day")
    illegal_minutes: dict[str, float] = Field(
        description="Double-parked / footpath minutes on this bay's link, mean per day",
    )
    revenue_inr: float = Field(description="Kerb revenue from this bay, mean per day")
    hours: list[int]
    heatmap: list[list[float]] = Field(description="Occupied minutes, rows = seeds, cols = hours")


class BusyBay(BaseModel):
    bay_id: str
    stops_per_day: float
    occupied_min_per_day: float


class BusiestBaysResponse(BaseModel):
    run_id: str
    n_seeds: int
    bays: list[BusyBay]


class ImpactMetric(BaseModel):
    a_mean: float
    b_mean: float
    effect: float = Field(description="Signed so that positive is good (b improves on a)")
    ci95: float | None = None
    p_value: float | None = None
    n: int


class ImpactResponse(BaseModel):
    a: str
    b: str
    method: Literal["paired", "welch", "single"]
    n_seeds: int
    metrics: dict[str, ImpactMetric]
    costs: dict[str, dict[str, float]] = Field(
        description="Programme cost breakdown per run, INR/day",
    )
    cards: dict[str, dict[str, Any]]
    economics: dict[str, float]


class DocResponse(BaseModel):
    name: str
    markdown: str


RunDetailResponse.model_rebuild()
