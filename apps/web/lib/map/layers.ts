/**
 * deck.gl layer factories. Layers are cheap descriptors; deck.gl diffs them.
 * Data arrays are stable references (memoised upstream) and accessors only
 * re-run when their updateTriggers change (time bin, occupancy signature),
 * so scrubbing within a bin and panning never recompute attributes.
 */
import { PathLayer, ScatterplotLayer, SolidPolygonLayer } from "@deck.gl/layers";
import { STOP_MODES, type LngLat, type StopIndex } from "./derive";
import type { BayDatum, PoiDatum, RoadDatum, SpeedMatrix } from "./derive";
import {
  BAY_BASE_HEIGHT_M,
  BAY_COLOR,
  BAY_HEIGHT_PER_VEHICLE_M,
  POI_COLOR,
  POI_LINE,
  POI_MIN_RADIUS_M,
  POI_RADIUS_PER_SQRT_RATE_M,
  speedColor,
  STUDY_OUTLINE,
  STOP_COLOR,
  STOP_HALO,
  STOP_MIN_PX,
  STOP_RADIUS_M,
} from "./visual";

/** Drawn road width by OSM class (metres, visual only). */
const ROAD_WIDTH_M: Record<string, number> = {
  primary: 6,
  secondary: 5,
  tertiary: 4,
  residential: 2.6,
  unclassified: 2.6,
  living_street: 2.2,
  service: 2,
};
const roadWidth = (hw: string) => ROAD_WIDTH_M[hw.split(" / ")[0].replace("_link", "")] ?? 2.4;

export function speedAt(m: SpeedMatrix | null, roadIndex: number, bin: number): number | null {
  if (!m) return null;
  const r = m.ratios[roadIndex * m.nBins + bin];
  return Number.isNaN(r) ? null : r;
}

export function roadsLayer(roads: RoadDatum[], speeds: SpeedMatrix | null, bin: number, visible: boolean, palette = false) {
  return new PathLayer<RoadDatum>({
    id: "roads",
    data: roads,
    visible,
    pickable: true,
    getPath: (d) => d.path,
    getWidth: (d) => roadWidth(d.highway),
    widthUnits: "meters",
    widthMinPixels: 1,
    capRounded: true,
    jointRounded: true,
    getColor: (d) => speedColor(speedAt(speeds, d.index, bin)),
    updateTriggers: { getColor: [speeds, bin, palette] },
    transitions: { getColor: 400 },
    parameters: { depthWriteEnabled: false },
  });
}

export function baysLayer(bays: BayDatum[], occ: Uint8Array, occSig: number, visible: boolean, animate: boolean, palette = false) {
  return new SolidPolygonLayer<BayDatum>({
    id: "bays",
    data: bays,
    visible,
    pickable: true,
    extruded: true,
    getPolygon: (d) => d.polygon,
    getElevation: (d) => BAY_BASE_HEIGHT_M + occ[d.index] * BAY_HEIGHT_PER_VEHICLE_M,
    getFillColor: (d) =>
      !d.legal ? BAY_COLOR.noStopping : occ[d.index] > 0 ? BAY_COLOR.legalOccupied : BAY_COLOR.legalEmpty,
    updateTriggers: { getElevation: occSig, getFillColor: [occSig, palette] },
    transitions: animate ? { getElevation: 350, getFillColor: 350 } : undefined,
    // Flat shading: in interleaved mode deck's default lights render small
    // extrusions near-black; colour must read as the legend says.
    material: false,
  });
}

export function poisLayer(pois: PoiDatum[], visible: boolean) {
  return new ScatterplotLayer<PoiDatum>({
    id: "pois",
    data: pois,
    visible,
    pickable: true,
    getPosition: (d) => d.position,
    getRadius: (d) => Math.max(POI_MIN_RADIUS_M, Math.sqrt(d.ratePerDay) * POI_RADIUS_PER_SQRT_RATE_M),
    radiusUnits: "meters",
    radiusMinPixels: 1.5,
    radiusMaxPixels: 6,
    stroked: true,
    getLineColor: POI_LINE,
    lineWidthMinPixels: 1,
    getFillColor: POI_COLOR,
    parameters: { depthWriteEnabled: false },
  });
}

/** Faint outline of the study area (network extraction circle). */
export function studyAreaLayer(hull: LngLat[]) {
  return new PathLayer<{ path: LngLat[] }>({
    id: "study-area",
    data: [{ path: hull }],
    getPath: (d) => d.path,
    getColor: STUDY_OUTLINE,
    getWidth: 1.5,
    widthUnits: "pixels",
    jointRounded: true,
    pickable: false,
    parameters: { depthWriteEnabled: false, depthCompare: "always" },
  });
}

/**
 * Vehicles stopped at the playhead. `ids` index into the StopIndex; the data
 * array only changes when the set of active stops changes.
 */
export function stopsLayer(stops: StopIndex, ids: number[], visible: boolean, palette = false) {
  return new ScatterplotLayer<number>({
    id: "stops",
    data: ids,
    visible,
    pickable: true,
    getPosition: (i) => stops.position[i],
    getFillColor: (i) => STOP_COLOR[STOP_MODES[stops.mode[i]]],
    updateTriggers: { getFillColor: palette },
    getRadius: STOP_RADIUS_M,
    radiusUnits: "meters",
    radiusMinPixels: STOP_MIN_PX,
    stroked: true,
    getLineColor: STOP_HALO,
    lineWidthMinPixels: 1.25,
    parameters: { depthWriteEnabled: false, depthCompare: "always" },
  });
}
