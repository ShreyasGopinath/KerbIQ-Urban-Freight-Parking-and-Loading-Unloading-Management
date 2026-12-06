/**
 * Day/night tint of the basemap tied to the simulated clock.
 *
 * Only basemap paint (buildings, background, 3D light) changes; deck.gl data
 * layers keep their exact colours, so the tint never alters what the data
 * says. Paint is updated only when the quantised light level changes (~40
 * steps across a day), never per frame.
 */
import type { Map as MlMap } from "maplibre-gl";
import { BUILDINGS_LAYER_ID } from "@/components/map/basemap";
import { lightAt } from "./sun";
import { BUILDING_COLOR, BUILDING_TOP_COLOR } from "./visual";

type RGB3 = [number, number, number];
function hex(c: string): RGB3 {
  return [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)) as RGB3;
}
/** Linear mix in sRGB; accepts "#rrggbb" or an RGB triple. */
function mix(a: string | RGB3, b: string | RGB3, k: number): RGB3 {
  const x = typeof a === "string" ? hex(a) : a;
  const y = typeof b === "string" ? hex(b) : b;
  return x.map((v, i) => v + (y[i] - v) * k) as RGB3;
}
const css = (c: RGB3) => `rgb(${c.map((v) => Math.round(v)).join(",")})`;

const NIGHT_BUILDING = "#0a1520";
const NIGHT_TOP = "#122633";
const GOLDEN = "#6b4a2a";
const NIGHT_LIGHT = "#8a9be0";
const DAY_LIGHT = "#ffffff";
const GOLDEN_LIGHT = "#ffc58a";

let lastKey = "";

export function applyDayNight(map: MlMap, t: number, enabled = true) {
  if (!map.getLayer(BUILDINGS_LAYER_ID)) return;
  const { day, golden } = enabled ? lightAt(t) : { day: 1, golden: 0 };
  const key = `${Math.round(day * 20)}|${Math.round(golden * 20)}`;
  if (key === lastKey) return;
  lastKey = key;
  const g = golden * 0.35;
  const base = css(mix(mix(NIGHT_BUILDING, BUILDING_COLOR, day), GOLDEN, g));
  const top = css(mix(mix(NIGHT_TOP, BUILDING_TOP_COLOR, day), GOLDEN, g));
  map.setPaintProperty(BUILDINGS_LAYER_ID, "fill-extrusion-color", [
    "interpolate", ["linear"], ["coalesce", ["get", "render_height"], 6], 0, base, 40, top,
  ]);
  map.setLight({
    anchor: "viewport",
    color: css(mix(mix(NIGHT_LIGHT, DAY_LIGHT, day), GOLDEN_LIGHT, golden * 0.6)),
    intensity: 0.25 + 0.3 * day,
  });
}

/** Reset so the next applyDayNight repaints (e.g. after a style reload). */
export function resetDayNight() {
  lastKey = "";
}
