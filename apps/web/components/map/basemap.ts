/**
 * Basemap setup: dark vector style + 3D buildings + attribution.
 * Building heights come from OpenMapTiles `render_height` (OSM `height` or
 * `building:levels`, otherwise a tile-schema default), so they are indicative.
 */
import { AttributionControl, Map as MlMap, type StyleSpecification } from "maplibre-gl";
import { MAP_STYLE_ATTRIBUTION, MAP_STYLE_URL, OSM_ATTRIBUTION } from "@/lib/env";
import { BUILDING_COLOR, BUILDING_TOP_COLOR } from "@/lib/map/visual";
import { presetById, zoomForWidth } from "@/lib/map/camera";
import { OFFLINE_STYLE_NAME, offlineStyle } from "@/lib/map/offlineStyle";

export const isOfflineStyle = (map: MlMap) => map.getStyle()?.name === OFFLINE_STYLE_NAME;

export const BUILDINGS_LAYER_ID = "kq-buildings-3d";

export function createBasemap(container: HTMLElement): MlMap {
  const p = presetById("overview");
  const map = new MlMap({
    container,
    style: MAP_STYLE_URL,
    center: p.center,
    zoom: zoomForWidth(p.zoom, container.clientWidth),
    pitch: p.pitch,
    bearing: p.bearing,
    maxPitch: 80,
    attributionControl: false,
    canvasContextAttributes: { antialias: true, powerPreference: "high-performance" },
  });
  // Wait until sources (and their TileJSON attribution) have loaded.
  // No network (or style host down): fall back to the bundled study-area extract.
  let fellBack = false;
  map.on("error", () => {
    if (fellBack || map.isStyleLoaded()) return;
    fellBack = true;
    map.setStyle(offlineStyle(window.location.origin));
  });
  map.once("idle", () => addAttribution(map));
  map.on("style.load", () => addBuildings(map));
  return map;
}

/**
 * OpenStreetMap and the style provider must always be credited. Most styles
 * declare this on their sources; add (as custom attribution) whatever is missing.
 */
function addAttribution(map: MlMap) {
  const declared = Object.keys(map.getStyle().sources)
    .map((id) => {
      const src = map.getSource(id) as { attribution?: string } | undefined;
      return src?.attribution ?? "";
    })
    .join(" ");
  const extra: string[] = [];
  if (!/openstreetmap/i.test(declared)) extra.push(OSM_ATTRIBUTION);
  if (MAP_STYLE_ATTRIBUTION && !declared.includes(MAP_STYLE_ATTRIBUTION)) extra.push(MAP_STYLE_ATTRIBUTION);
  map.addControl(new AttributionControl({ compact: false, customAttribution: extra }), "bottom-right");
}

/** First label layer, so buildings render beneath street names. */
function firstSymbolLayer(map: MlMap): string | undefined {
  return map.getStyle().layers?.find((l) => l.type === "symbol")?.id;
}

function vectorSourceId(style: StyleSpecification): string | undefined {
  if (style.sources["openmaptiles"]) return "openmaptiles";
  return Object.entries(style.sources).find(([, s]) => s.type === "vector")?.[0];
}

function addBuildings(map: MlMap) {
  const style = map.getStyle();
  const source = vectorSourceId(style);
  if (!source || map.getLayer(BUILDINGS_LAYER_ID)) return;
  // Hide the flat footprint layer; the extrusion replaces it.
  for (const l of style.layers ?? []) {
    if ("source-layer" in l && l["source-layer"] === "building" && l.type === "fill") {
      map.setLayoutProperty(l.id, "visibility", "none");
    }
  }
  map.addLayer(
    {
      id: BUILDINGS_LAYER_ID,
      type: "fill-extrusion",
      source,
      "source-layer": "building",
      minzoom: 14,
      paint: {
        "fill-extrusion-color": [
          "interpolate", ["linear"], ["coalesce", ["get", "render_height"], 6],
          0, BUILDING_COLOR, 40, BUILDING_TOP_COLOR,
        ],
        "fill-extrusion-height": ["coalesce", ["get", "render_height"], 6],
        "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
        "fill-extrusion-opacity": ["interpolate", ["linear"], ["zoom"], 14, 0, 15, 0.82],
        "fill-extrusion-vertical-gradient": true,
      },
    },
    firstSymbolLayer(map),
  );
}
