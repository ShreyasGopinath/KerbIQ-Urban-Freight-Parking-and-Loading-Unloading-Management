"""Fetch the OpenFreeMap vector tiles covering the study area for offline demos.

Saves raw Mapbox Vector Tiles to apps/web/public/offline/tiles/{z}/{x}/{y}.pbf
(zoom 12-15; MapLibre overzooms beyond 15). Data: OpenStreetMap contributors,
OpenMapTiles schema, served by OpenFreeMap; attribution is kept in the offline
style. Data files only; nothing is executed.

Usage: python scripts/fetch_offline_tiles.py
"""

from __future__ import annotations

import gzip
import json
import math
import urllib.request
from pathlib import Path

TILEJSON = "https://tiles.openfreemap.org/planet"
# Study area (network extent + margin), degrees.
WEST, SOUTH, EAST, NORTH = 77.596, 12.973, 77.624, 12.997
ZOOMS = range(12, 16)
OUT = Path(__file__).resolve().parents[1] / "apps/web/public/offline/tiles"
UA = {"User-Agent": "kerbiq-offline-demo/0.1"}


def tile_xy(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2**z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        body: bytes = r.read()
        if r.headers.get("Content-Encoding") == "gzip" or body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        return body


def main() -> None:
    tj = json.loads(get(TILEJSON))
    template = tj["tiles"][0]
    n = 0
    for z in ZOOMS:
        x0, y0 = tile_xy(WEST, NORTH, z)
        x1, y1 = tile_xy(EAST, SOUTH, z)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                path = OUT / str(z) / str(x) / f"{y}.pbf"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(get(template.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y))))
                n += 1
    (OUT.parent / "SOURCE.txt").write_text(
        f"Vector tiles z{min(ZOOMS)}-{max(ZOOMS)} for bbox {WEST},{SOUTH},{EAST},{NORTH}\n"
        f"Source: {template}\n© OpenStreetMap contributors, OpenMapTiles, served by OpenFreeMap\n"
    )
    print(f"{n} tiles -> {OUT}")


if __name__ == "__main__":
    main()
