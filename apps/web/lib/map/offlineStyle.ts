/**
 * Offline basemap: the study-area OpenMapTiles extract in public/offline/tiles
 * (scripts/fetch_offline_tiles.py), drawn with a minimal dark style. No
 * labels (they need font downloads). Used when the online style can't load.
 */
import type { StyleSpecification } from "maplibre-gl";

export const OFFLINE_STYLE_NAME = "kerbiq-offline";

export function offlineStyle(origin: string): StyleSpecification {
  return {
    version: 8,
    name: OFFLINE_STYLE_NAME,
    sources: {
      openmaptiles: {
        type: "vector",
        tiles: [`${origin}/offline/tiles/{z}/{x}/{y}.pbf`],
        minzoom: 12,
        maxzoom: 15,
        bounds: [77.596, 12.973, 77.624, 12.997],
        attribution:
          '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a> ' +
          '<a href="https://openmaptiles.org/" target="_blank" rel="noopener">© OpenMapTiles</a> ' +
          '<a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> (offline extract)',
      },
    },
    layers: [
      { id: "background", type: "background", paint: { "background-color": "#0b1216" } },
      { id: "park", type: "fill", source: "openmaptiles", "source-layer": "park", paint: { "fill-color": "#0f1c1b" } },
      { id: "landcover", type: "fill", source: "openmaptiles", "source-layer": "landcover", paint: { "fill-color": "#0e1a18", "fill-opacity": 0.6 } },
      { id: "water", type: "fill", source: "openmaptiles", "source-layer": "water", paint: { "fill-color": "#08202b" } },
      {
        id: "roads",
        type: "line",
        source: "openmaptiles",
        "source-layer": "transportation",
        paint: {
          "line-color": "#1f2a2e",
          "line-width": ["interpolate", ["linear"], ["zoom"], 12, 0.5, 16, ["match", ["get", "class"], ["primary", "secondary", "trunk"], 9, ["tertiary"], 7, 4]],
        },
      },
      { id: "building", type: "fill", source: "openmaptiles", "source-layer": "building", paint: { "fill-color": "#132a33" } },
    ],
  };
}
