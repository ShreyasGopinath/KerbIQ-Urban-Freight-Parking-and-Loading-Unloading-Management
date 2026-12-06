"""Generate a reproducible day of delivery events using a seeded numpy Generator.

Same seed + same config → identical deliveries.parquet.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from kerbiq.config import SimParams

CACHE_DELIVERIES = Path("data/processed/deliveries.parquet")

# Time-of-day bucket boundaries (seconds since midnight)
_TOD_BUCKETS = [(6 * 3600, 10 * 3600), (10 * 3600, 14 * 3600),
                (14 * 3600, 18 * 3600), (18 * 3600, 22 * 3600)]

SCHEMA = pa.schema([
    pa.field("delivery_id", pa.int64()),
    pa.field("poi_id", pa.string()),
    pa.field("edge_u", pa.int64()),
    pa.field("edge_v", pa.int64()),
    pa.field("edge_key", pa.int64()),
    pa.field("offset_m", pa.float64()),
    pa.field("arrival_time_s", pa.float64()),
    pa.field("dwell_s", pa.float64()),
    pa.field("vehicle_class", pa.string()),
    pa.field("seed", pa.int64()),
])


def _sample_arrival_time(
    rng: np.random.Generator,
    weights: list[float],
) -> float:
    """Draw one arrival time (seconds since midnight) from the TOD profile."""
    bucket_idx = int(rng.choice(len(_TOD_BUCKETS), p=weights))
    start, end = _TOD_BUCKETS[bucket_idx]
    return float(rng.uniform(start, end))


def _sample_vehicle_class(
    rng: np.random.Generator,
    shares: dict[str, float],
) -> str:
    classes = list(shares.keys())
    probs = np.array([shares[c] for c in classes], dtype=float)
    probs /= probs.sum()
    return str(classes[int(rng.choice(len(classes), p=probs))])


def build_demand(
    params: SimParams,
    pois: gpd.GeoDataFrame,
    rng: np.random.Generator | None = None,
    *,
    cache_path: Path | None = None,
) -> pd.DataFrame:
    """Generate delivery events for one day.

    Args:
        params: validated SimParams
        pois: GeoDataFrame from build_pois
        rng: seeded Generator; if None, uses params.demand.seed
        cache_path: override output path (used in tests)
    """
    if rng is None:
        rng = np.random.default_rng(params.demand.seed)

    path = cache_path if cache_path is not None else CACHE_DELIVERIES
    path.parent.mkdir(parents=True, exist_ok=True)

    dem = params.demand
    dwell_cfg = params.dwell
    scale = dem.demand_scale

    min_dwell_s = dwell_cfg.dwell_min_clip_min * 60.0
    max_dwell_s = dwell_cfg.dwell_max_clip_min * 60.0

    rows: list[dict[str, object]] = []
    delivery_id = 0

    for _, poi_row in pois.iterrows():
        category = str(poi_row.get("category", "other"))
        default_rate = dem.delivery_rates_per_day.get("other", 2.0)
        base_rate = float(poi_row.get("delivery_rate_per_day", default_rate))
        n = int(rng.poisson(base_rate * scale))
        if n == 0:
            continue

        _default_weights = [0.25, 0.25, 0.25, 0.25]
        tod_weights_raw = (
            dem.tod_profiles.get(category)
            or dem.tod_profiles.get("other")
            or _default_weights
        )
        tod_weights = list(tod_weights_raw)
        w_sum = sum(tod_weights)
        tod_weights = [w / w_sum for w in tod_weights]

        class_shares = (
            dem.vehicle_class_shares.get(category)
            or dem.vehicle_class_shares.get("default")
            or {"lcv": 1.0}
        )

        for _ in range(n):
            arrival_s = _sample_arrival_time(rng, tod_weights)
            vehicle_class = _sample_vehicle_class(rng, class_shares)

            lp = dwell_cfg.lognormal_params.get(vehicle_class)
            if lp is not None:
                raw_min = float(np.exp(rng.normal(lp.mu, lp.sigma)))
            else:
                raw_min = float(rng.uniform(2.0, 10.0))
            dwell_s = float(np.clip(raw_min * 60.0, min_dwell_s, max_dwell_s))

            rows.append({
                "delivery_id": delivery_id,
                "poi_id": str(poi_row.get("poi_id", "")),
                "edge_u": int(poi_row.get("edge_u", 0)),
                "edge_v": int(poi_row.get("edge_v", 0)),
                "edge_key": int(poi_row.get("edge_key", 0)),
                "offset_m": float(poi_row.get("offset_m", 0.0)),
                "arrival_time_s": round(arrival_s, 1),
                "dwell_s": round(dwell_s, 1),
                "vehicle_class": vehicle_class,
                "seed": int(params.demand.seed),
            })
            delivery_id += 1

    if rows:
        df = pd.DataFrame(rows)
    else:
        df = pd.DataFrame(columns=[f.name for f in SCHEMA])

    df = df.sort_values("arrival_time_s").reset_index(drop=True)
    df["delivery_id"] = range(len(df))

    # Cast to schema types
    for col in ["delivery_id", "edge_u", "edge_v", "edge_key", "seed"]:
        if col in df.columns:
            df[col] = df[col].astype("int64")
    for col in ["offset_m", "arrival_time_s", "dwell_s"]:
        if col in df.columns:
            df[col] = df[col].astype("float64")

    table = pa.Table.from_pandas(df, schema=SCHEMA, preserve_index=False)
    pq.write_table(table, path)

    return df


def _print_stats(df: pd.DataFrame) -> None:
    total = len(df)
    by_class = df["vehicle_class"].value_counts().to_dict()
    df["hour"] = (df["arrival_time_s"] // 3600).astype(int)
    by_hour = df.groupby("hour").size().to_dict()
    print(f"Deliveries | total: {total}  by class: {by_class}")
    print(f"           | by hour: {dict(sorted(by_hour.items()))}")


if __name__ == "__main__":
    from kerbiq.config import SimParams as _SP
    from kerbiq.data.network import build_network
    from kerbiq.data.pois import build_pois

    _params = _SP.load(Path("../../config/params.yaml"))
    _G = build_network(_params)
    _pois = build_pois(_params, _G)
    _rng = np.random.default_rng(_params.demand.seed)
    _df = build_demand(_params, _pois, _rng)
    _print_stats(_df)
