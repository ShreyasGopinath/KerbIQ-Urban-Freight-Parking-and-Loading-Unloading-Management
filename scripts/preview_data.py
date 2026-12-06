"""Generate an interactive HTML preview map of the study area data.

Outputs: data/processed/preview.html
Run from repo root: uv run python scripts/preview_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running from repo root without installing
sys.path.insert(0, str(Path(__file__).parent.parent / "services" / "sim"))

import folium  # type: ignore[import-untyped]
import folium.plugins  # type: ignore[import-untyped]
import geopandas as gpd
import osmnx as ox
import pandas as pd
from kerbiq.config import SimParams

PARAMS_PATH = Path("config/params.yaml")
NETWORK_EDGES = Path("data/processed/network_edges.geojson")
KERB_PATH = Path("data/processed/kerb_inventory.geojson")
POIS_PARQUET = Path("data/processed/pois.parquet")
DELIVERIES_PARQUET = Path("data/processed/deliveries.parquet")
OUTPUT_HTML = Path("data/processed/preview.html")

CATEGORY_COLOURS = {
    "grocery": "green",
    "restaurant": "orange",
    "clothing": "purple",
    "electronics": "blue",
    "pharmacy": "red",
    "other": "gray",
}


def _load_pois() -> gpd.GeoDataFrame | None:
    if not POIS_PARQUET.exists():
        return None
    df = pd.read_parquet(POIS_PARQUET)
    if "geometry_wkt" in df.columns:
        df["geometry"] = gpd.GeoSeries.from_wkt(df["geometry_wkt"])
    return gpd.GeoDataFrame(df, geometry="geometry", crs="EPSG:4326")


def main() -> None:
    params = SimParams.load(PARAMS_PATH)
    centre = (params.network.study_centre_lat, params.network.study_centre_lon)

    m = folium.Map(location=list(centre), zoom_start=16, tiles="CartoDB dark_matter")

    # ── Network edges ──────────────────────────────────────────────────────────
    if NETWORK_EDGES.exists():
        edges = gpd.read_file(NETWORK_EDGES)
        edge_layer = folium.FeatureGroup(name="Network edges", show=True)
        for _, row in edges.iterrows():
            if row.geometry is None:
                continue
            coords = [(y, x) for x, y in row.geometry.coords]
            cap = row.get("capacity_veh_h", 500)
            colour = "#00bcd4" if cap >= 900 else "#607d8b" if cap >= 500 else "#37474f"
            folium.PolyLine(
                coords,
                color=colour,
                weight=2,
                opacity=0.7,
                tooltip=f"highway: {row.get('highway')} | cap: {cap} veh/h",
            ).add_to(edge_layer)
        edge_layer.add_to(m)
        print(f"Network  |  edges loaded: {len(edges)}")

    # ── Kerb bays ──────────────────────────────────────────────────────────────
    if KERB_PATH.exists():
        kerb = gpd.read_file(KERB_PATH)
        bay_layer = folium.FeatureGroup(name="Kerb bays", show=True)
        legal_count = 0
        illegal_count = 0
        for _, row in kerb.iterrows():
            if row.geometry is None:
                continue
            legal = int(row.get("legal_flag", 1))
            colour = "#4caf50" if legal else "#f44336"
            if legal:
                legal_count += 1
            else:
                illegal_count += 1
            cx = row.get("centroid_x") or row.geometry.centroid.x
            cy = row.get("centroid_y") or row.geometry.centroid.y
            folium.CircleMarker(
                location=[cy, cx],
                radius=3,
                color=colour,
                fill=True,
                fill_opacity=0.8,
                tooltip=f"bay: {row.get('bay_id')} | legal: {bool(legal)} | len: {row.get('length_m', '?')} m",
            ).add_to(bay_layer)
        bay_layer.add_to(m)
        total_bays = len(kerb)
        share = legal_count / total_bays if total_bays else 0.0
        print(f"Bays     |  total: {total_bays}  legal: {legal_count}  illegal: {illegal_count}  share: {share:.1%}")

    # ── POIs ───────────────────────────────────────────────────────────────────
    pois = _load_pois()
    if pois is not None and not pois.empty:
        poi_layer = folium.FeatureGroup(name="POIs", show=True)
        for _, row in pois.iterrows():
            cat = str(row.get("category", "other"))
            colour = CATEGORY_COLOURS.get(cat, "gray")
            pt = row.geometry
            folium.CircleMarker(
                location=[pt.y, pt.x],
                radius=5,
                color=colour,
                fill=True,
                fill_opacity=0.9,
                tooltip=f"{row.get('name', row.get('poi_id', ''))} ({cat})",
            ).add_to(poi_layer)
        poi_layer.add_to(m)
        print(f"POIs     |  total: {len(pois)}  by category: {pois['category'].value_counts().to_dict()}")

    # ── Demand heatmap ─────────────────────────────────────────────────────────
    if DELIVERIES_PARQUET.exists() and pois is not None and not pois.empty:
        deliveries = pd.read_parquet(DELIVERIES_PARQUET)
        poi_coords = pois.set_index("poi_id")[["geometry"]].copy()
        poi_coords["lat"] = poi_coords["geometry"].y
        poi_coords["lon"] = poi_coords["geometry"].x
        merged = deliveries.merge(
            poi_coords[["lat", "lon"]], left_on="poi_id", right_index=True, how="left"
        ).dropna(subset=["lat", "lon"])
        if not merged.empty:
            heat_data = merged[["lat", "lon"]].values.tolist()
            folium.plugins.HeatMap(heat_data, name="Demand heatmap", show=False).add_to(m)
        print(f"Deliveries | total: {len(deliveries)}  by class: {deliveries['vehicle_class'].value_counts().to_dict()}")
        deliveries["hour"] = (deliveries["arrival_time_s"] // 3600).astype(int)
        by_hour = deliveries.groupby("hour").size().to_dict()
        print(f"           | by hour: {dict(sorted(by_hour.items()))}")

    folium.LayerControl(collapsed=False).add_to(m)

    OUTPUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(OUTPUT_HTML))
    print(f"\nPreview saved → {OUTPUT_HTML}")


if __name__ == "__main__":
    main()
