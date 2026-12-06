"""Download shop/amenity POIs, categorise, snap to nearest edge, and cache."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
from shapely.geometry import Point

from kerbiq.config import SimParams

CACHE_POIS = Path("data/processed/pois.parquet")


def _snap_to_edges(
    gdf: gpd.GeoDataFrame,
    G: nx.MultiDiGraph,
) -> gpd.GeoDataFrame:
    """Add edge_u, edge_v, edge_key, offset_m columns to gdf (projected CRS)."""
    xs = gdf.geometry.x.to_numpy()
    ys = gdf.geometry.y.to_numpy()

    # nearest_edges returns (u, v, key) tuples
    edges = ox.nearest_edges(G, xs, ys)
    edge_u = []
    edge_v = []
    edge_key = []
    offset_m = []

    edges_gdf = ox.graph_to_gdfs(G, nodes=False)

    for idx, (u, v, k) in enumerate(edges):
        edge_u.append(int(u))
        edge_v.append(int(v))
        edge_key.append(int(k))
        # project point onto edge line to get offset
        try:
            line = edges_gdf.loc[(u, v, k), "geometry"]
            pt = Point(xs[idx], ys[idx])
            offset_m.append(float(line.project(pt)))
        except KeyError:
            offset_m.append(0.0)

    gdf = gdf.copy()
    gdf["edge_u"] = edge_u
    gdf["edge_v"] = edge_v
    gdf["edge_key"] = edge_key
    gdf["offset_m"] = offset_m
    return gdf


def build_pois(
    params: SimParams,
    graph: nx.MultiDiGraph,
    *,
    force: bool = False,
    cache_path: Path | None = None,
) -> gpd.GeoDataFrame:
    """Return GeoDataFrame of delivery-relevant POIs snapped to network edges.

    Loads from cache if available and force=False.
    """
    path = cache_path if cache_path is not None else CACHE_POIS
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists() and not force:
        df = pd.read_parquet(path)
        geom = gpd.GeoSeries.from_wkt(df["geometry_wkt"])
        return gpd.GeoDataFrame(df, geometry=geom, crs="EPSG:4326")

    net = params.network
    poi_cfg = params.poi
    centre = (net.study_centre_lat, net.study_centre_lon)
    radius = int(net.study_radius_m)

    frames: list[gpd.GeoDataFrame] = []

    tags: dict[str, bool | str | list[str]] = {}
    if poi_cfg.osm_shop_tags:
        tags["shop"] = list(poi_cfg.osm_shop_tags)
    if poi_cfg.osm_amenity_tags:
        tags["amenity"] = list(poi_cfg.osm_amenity_tags)

    if tags:
        ox.settings.requests_timeout = 60
        ox.settings.overpass_rate_limit = False
        try:
            gdf_all = ox.features_from_point(centre, tags=tags, dist=radius)
            shop_col = (
                gdf_all["shop"] if "shop" in gdf_all.columns else pd.Series(dtype=object)
            )
            amen_col = (
                gdf_all["amenity"] if "amenity" in gdf_all.columns else pd.Series(dtype=object)
            )
            gdf_all["_osm_tag"] = shop_col.fillna(amen_col).fillna("other")
            frames.append(gdf_all)
        except Exception:  # noqa: BLE001 — area may have no matching POIs
            pass

    if not frames:
        # Return empty GeoDataFrame with correct schema
        return _empty_pois_gdf()

    combined: gpd.GeoDataFrame = pd.concat(frames)
    combined = combined.reset_index()

    # Use centroid for polygonal POIs
    combined["geometry"] = combined["geometry"].centroid

    # Deduplicate by osmid
    if "osmid" in combined.columns:
        combined = combined.drop_duplicates(subset=["osmid"])
    combined = combined.reset_index(drop=True)
    combined["poi_id"] = [f"poi_{i}" for i in range(len(combined))]

    # Map OSM tag → category
    tag_map = poi_cfg.tag_to_category
    combined["category"] = combined["_osm_tag"].map(tag_map).fillna("other")

    # Delivery rate from demand config
    rates = params.demand.delivery_rates_per_day
    combined["delivery_rate_per_day"] = combined["category"].map(rates).fillna(
        rates.get("other", 2.0)
    )

    # Snap to network (project first)
    proj_crs = params.network.crs
    combined_proj = combined.to_crs(proj_crs)
    combined_proj = _snap_to_edges(combined_proj, graph)

    # Back to WGS84 for storage
    result = combined_proj.to_crs("EPSG:4326")

    # Keep only needed columns
    keep = ["poi_id", "_osm_tag", "category", "geometry", "edge_u", "edge_v", "edge_key",
            "offset_m", "delivery_rate_per_day"]
    name_col = "name" if "name" in result.columns else None
    if name_col:
        keep = [name_col] + keep
    result = result[[c for c in keep if c in result.columns]].copy()

    # Serialise geometry as WKT for parquet
    result["geometry_wkt"] = result["geometry"].to_wkt()
    result_no_geom = result.drop(columns=["geometry"])
    result_no_geom.to_parquet(path, index=False)

    return result


def _empty_pois_gdf() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        columns=["poi_id", "category", "geometry", "edge_u", "edge_v",
                 "edge_key", "offset_m", "delivery_rate_per_day"],
        geometry="geometry",
        crs="EPSG:4326",
    )


def _print_stats(gdf: gpd.GeoDataFrame) -> None:
    total = len(gdf)
    by_cat = gdf["category"].value_counts().to_dict()
    print(f"POIs     |  total: {total}  by category: {by_cat}")


if __name__ == "__main__":
    from kerbiq.config import SimParams as _SP
    from kerbiq.data.network import build_network

    _params = _SP.load(Path("../../config/params.yaml"))
    _G = build_network(_params)
    _pois = build_pois(_params, _G)
    _print_stats(_pois)
