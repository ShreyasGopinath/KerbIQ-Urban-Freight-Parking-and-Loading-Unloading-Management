"""Tests for kerb bay generation: junction buffer, no overlaps, overrides."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import networkx as nx
from shapely.geometry import LineString

from kerbiq.config import (
    ChoiceParams,
    CongestionParams,
    DemandParams,
    DwellParams,
    EconomicsParams,
    EmissionsParams,
    EnforcementParams,
    KerbParams,
    NetworkParams,
    PoiParams,
    SimParams,
    VehicleFootprint,
    VehiclesParams,
)
from kerbiq.data.kerb import (
    _apply_overrides,
    _junction_node_ids,
    _kerb_sides,
    _split_edge_into_bays,
    _trim_junction_ends,
)


def _make_params(
    bay_length_m: float = 6.0,
    junction_buffer_m: float = 15.0,
    legal_share: float = 0.6,
) -> SimParams:
    return SimParams(
        network=NetworkParams(
            study_centre_lat=12.985,
            study_centre_lon=77.610,
            study_radius_m=700,
            highway_speed_kmh={"residential": 20, "secondary": 30, "tertiary": 25, "service": 15},
            highway_lanes_default={"residential": 1, "secondary": 2, "tertiary": 2, "service": 1},
            highway_base_cap_veh_h_per_lane={
                "residential": 400, "secondary": 900, "tertiary": 750, "service": 300
            },
        ),
        kerb=KerbParams(
            bay_length_m=bay_length_m,
            junction_buffer_m=junction_buffer_m,
            legal_share=legal_share,
        ),
        vehicles=VehiclesParams(footprints={
            "lcv": VehicleFootprint(length_m=5.0, width_m=1.9),
            "goods3w": VehicleFootprint(length_m=3.5, width_m=1.4),
        }),
        dwell=DwellParams(),
        demand=DemandParams(),
        poi=PoiParams(),
        choice=ChoiceParams(),
        congestion=CongestionParams(),
        enforcement=EnforcementParams(),
        emissions=EmissionsParams(),
        economics=EconomicsParams(),
    )


def test_bays_on_simple_edge() -> None:
    """50 m edge, bay_length 6 m: 8 full bays + residual 2 m (≥ min_residual 1 m) = 9 bays/side."""
    params = _make_params(bay_length_m=6.0)
    line = LineString([(0, 0), (50, 0)])
    bays = _split_edge_into_bays(1, 2, 0, line, params)
    # 2 sides × 9 bays = 18
    assert len(bays) == 18


def test_no_bays_on_short_edge() -> None:
    """Edge shorter than bay_length_m → no bays."""
    params = _make_params(bay_length_m=10.0)
    line = LineString([(0, 0), (5, 0)])
    bays = _split_edge_into_bays(1, 2, 0, line, params)
    assert len(bays) == 0


def test_bay_ids_unique() -> None:
    params = _make_params()
    line = LineString([(0, 0), (60, 0)])
    bays = _split_edge_into_bays(1, 2, 0, line, params)
    ids = [b["bay_id"] for b in bays]
    assert len(ids) == len(set(ids))


def test_capacity_per_class() -> None:
    params = _make_params(bay_length_m=6.0)
    line = LineString([(0, 0), (6, 0)])
    bays = _split_edge_into_bays(1, 2, 0, line, params)
    for bay in bays:
        # lcv: floor(6/5) = 1
        assert bay["cap_lcv"] == 1
        # goods3w: floor(6/3.5) = 1
        assert bay["cap_goods3w"] == 1


def test_legal_share_deterministic() -> None:
    """Same params → same legal_flag assignments."""
    params = _make_params(legal_share=0.5)
    line = LineString([(0, 0), (60, 0)])
    bays1 = _split_edge_into_bays(1, 2, 0, line, params)
    bays2 = _split_edge_into_bays(1, 2, 0, line, params)
    flags1 = [b["legal_flag"] for b in bays1]
    flags2 = [b["legal_flag"] for b in bays2]
    assert flags1 == flags2


def test_override_delete(tmp_path: Path) -> None:
    params = _make_params()
    line = LineString([(0, 0), (60, 0)])
    bays = _split_edge_into_bays(1, 2, 0, line, params)
    gdf = gpd.GeoDataFrame(bays, geometry="geometry", crs="EPSG:4326")
    target_id = bays[0]["bay_id"]

    # Write override
    ovr_path = tmp_path / "kerb_overrides.geojson"
    ovr = gpd.GeoDataFrame(
        [{"bay_id": target_id, "action": "delete", "geometry": bays[0]["geometry"]}],
        geometry="geometry",
        crs="EPSG:4326",
    )
    ovr.to_file(ovr_path, driver="GeoJSON")

    result = _apply_overrides(gdf, ovr_path)
    assert target_id not in result["bay_id"].values


def test_override_update(tmp_path: Path) -> None:
    params = _make_params()
    line = LineString([(0, 0), (60, 0)])
    bays = _split_edge_into_bays(1, 2, 0, line, params)
    gdf = gpd.GeoDataFrame(bays, geometry="geometry", crs="EPSG:4326")
    target_id = bays[0]["bay_id"]

    ovr_path = tmp_path / "kerb_overrides.geojson"
    new_flag = 1 - int(bays[0]["legal_flag"])  # flip
    ovr = gpd.GeoDataFrame(
        [{"bay_id": target_id, "action": "update",
          "legal_flag": new_flag, "geometry": bays[0]["geometry"]}],
        geometry="geometry",
        crs="EPSG:4326",
    )
    ovr.to_file(ovr_path, driver="GeoJSON")

    result = _apply_overrides(gdf, ovr_path)
    updated = result[result["bay_id"] == target_id]
    assert int(updated["legal_flag"].iloc[0]) == new_flag


# ── Regression: junction detection and kerb ownership (2026-12-01) ───────────


def _two_way(G: nx.MultiDiGraph, a: int, b: int) -> None:
    G.add_edge(a, b, key=0)
    G.add_edge(b, a, key=0)


def test_midblock_node_on_two_way_street_is_not_a_junction() -> None:
    """Regression: directed degree 4 at a mid-block node used to count as a junction."""
    G = nx.MultiDiGraph()
    _two_way(G, 1, 2)
    _two_way(G, 2, 3)
    assert _junction_node_ids(G) == set()


def test_three_way_node_is_a_junction() -> None:
    G = nx.MultiDiGraph()
    for leaf in (2, 3, 4):
        _two_way(G, 1, leaf)
    G.add_edge(5, 1, key=0)  # one-way approach adds a 4th distinct neighbour
    assert _junction_node_ids(G) == {1}


def test_edge_between_two_junctions_keeps_its_middle() -> None:
    """Regression: edges with junctions at both ends used to be dropped entirely."""
    line = LineString([(0, 0), (80, 0)])
    trimmed = _trim_junction_ends(line, True, True, 15.0)
    assert trimmed is not None
    assert abs(trimmed.length - 50.0) < 1e-9
    assert trimmed.coords[0] == (15.0, 0.0)


def test_short_edge_between_junctions_has_no_kerb() -> None:
    assert _trim_junction_ends(LineString([(0, 0), (25, 0)]), True, True, 15.0) is None


def test_no_trim_without_junctions() -> None:
    line = LineString([(0, 0), (40, 0)])
    assert _trim_junction_ends(line, False, False, 15.0) is line


def test_two_way_edge_owns_only_nearside_kerb() -> None:
    """Each physical kerb is represented once: two-way edges own their left kerb only."""
    params = _make_params(bay_length_m=6.0)
    line = LineString([(0, 0), (50, 0)])
    two_way = _split_edge_into_bays(1, 2, 0, line, params, sides=_kerb_sides(False))
    one_way = _split_edge_into_bays(1, 2, 0, line, params, sides=_kerb_sides(True))
    assert {b["side"] for b in two_way} == {"L"}
    assert {b["side"] for b in one_way} == {"L", "R"}
    assert len(one_way) == 2 * len(two_way)


def test_two_way_street_total_kerb_equals_two_kerbs() -> None:
    """Both directions of a two-way street together yield exactly two kerb lines."""
    params = _make_params(bay_length_m=6.0)
    fwd = _split_edge_into_bays(1, 2, 0, LineString([(0, 0), (50, 0)]), params, _kerb_sides(False))
    rev = _split_edge_into_bays(2, 1, 0, LineString([(50, 0), (0, 0)]), params, _kerb_sides(False))
    ys = {round(float(b["centroid_y"]), 3) for b in fwd + rev}  # type: ignore[arg-type]
    assert ys == {1.5, -1.5}
