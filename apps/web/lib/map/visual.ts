/**
 * Visual encodings for map layers. These are rendering constants, not model
 * parameters: they never feed the simulation (model parameters live in
 * config/params.yaml).
 */
export type RGBA = [number, number, number, number];

type RGB3 = [number, number, number];

/**
 * Status palettes. "standard" is the brand set; "cvd" is the colour-blind-safe
 * set (Okabe–Ito hues), validated with the dataviz validator on #0e1a20, all
 * pairs: CVD ΔE ≥ 11.0, normal-vision ΔE ≥ 18.4, contrast ≥ 3:1. (The standard
 * set's flow/ok pair is only ΔE 8.6 apart; there, mark type and labels carry
 * the distinction.) Switched at runtime with setPalette().
 */
export const PALETTES: Record<"standard" | "cvd", Record<"flow" | "stress" | "block" | "ok", RGB3>> = {
  standard: { flow: [45, 212, 191], stress: [245, 181, 68], block: [244, 96, 92], ok: [110, 231, 160] },
  cvd: { flow: [0, 158, 115], stress: [240, 228, 66], block: [213, 94, 0], ok: [86, 180, 233] },
};

/** Current colours. Arrays are mutated in place by setPalette so every reference updates. */
export const RGB: Record<"flow" | "stress" | "block" | "ok" | "kerbNone" | "ink" | "roadIdle", RGB3> = {
  flow: [...PALETTES.standard.flow],
  stress: [...PALETTES.standard.stress],
  block: [...PALETTES.standard.block],
  ok: [...PALETTES.standard.ok],
  kerbNone: [91, 111, 118],
  ink: [230, 241, 243],
  roadIdle: [120, 150, 158],
};

/**
 * Speed-ratio ramp (free-flow time / BPR time). Fixed, absolute stops so the
 * same colour means the same congestion in every scenario; the scale is never
 * stretched to the data range.
 */
export const SPEED_STOPS: readonly { at: number; rgb: readonly [number, number, number]; label: string }[] = [
  { at: 0.5, rgb: RGB.block, label: "≤ 0.5" },
  { at: 0.75, rgb: RGB.stress, label: "0.75" },
  { at: 0.95, rgb: RGB.flow, label: "≥ 0.95" },
];

/**
 * Opacity also encodes congestion: free-flowing roads recede (calm base),
 * congested roads come forward. Hue alone still carries the value.
 */
const ALPHA_FREE = 85;
const ALPHA_CONGESTED = 245;
function speedAlpha(ratio: number): number {
  const k = Math.min(1, Math.max(0, (0.95 - ratio) / (0.95 - 0.75)));
  return ALPHA_FREE + (ALPHA_CONGESTED - ALPHA_FREE) * k;
}

export function speedColor(ratio: number | null): RGBA {
  if (ratio === null || Number.isNaN(ratio)) return [...RGB.roadIdle, 90];
  const alpha = speedAlpha(ratio);
  const s = SPEED_STOPS;
  if (ratio <= s[0].at) return [...s[0].rgb, alpha];
  for (let i = 1; i < s.length; i++) {
    if (ratio <= s[i].at) {
      const k = (ratio - s[i - 1].at) / (s[i].at - s[i - 1].at);
      const a = s[i - 1].rgb;
      const b = s[i].rgb;
      return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k, alpha];
    }
  }
  return [...s[s.length - 1].rgb, alpha];
}

/** Kerb strip geometry (metres): width of the drawn strip, gap trimmed from each end. */
export const BAY_STRIP_WIDTH_M = 2.2;
export const BAY_END_GAP_M = 0.35;
/** Extrusion: idle bays sit flat, each parked vehicle adds height. */
export const BAY_BASE_HEIGHT_M = 0.6;
export const BAY_HEIGHT_PER_VEHICLE_M = 4;

export const BAY_COLOR = {
  legalEmpty: [...RGB.flow, 150] as RGBA,
  legalOccupied: [...RGB.ok, 255] as RGBA,
  noStopping: [...RGB.kerbNone, 140] as RGBA,
};

/** POI dots: radius ∝ sqrt(deliveries/day) so area ∝ demand. */
export const POI_RADIUS_PER_SQRT_RATE_M = 1.5;
export const POI_MIN_RADIUS_M = 1.2;
export const POI_COLOR: RGBA = [230, 241, 243, 120];
export const POI_LINE: RGBA = [6, 18, 26, 200];

/** Building extrusion colours (basemap fill-extrusion layer). */
export const BUILDING_COLOR = "#132a33";
export const BUILDING_TOP_COLOR = "#1b3a45";

/** Study-area outline (network convex hull). */
export const STUDY_OUTLINE: RGBA = [148, 226, 236, 110];

/**
 * Stopped vehicles at the playhead, by where they stopped. Same semantic
 * palette as everywhere else: compliant green, stress amber, blockage red.
 */
export const STOP_COLOR: Record<"legal" | "footpath" | "double", RGBA> = {
  legal: [...RGB.ok, 235],
  footpath: [...RGB.stress, 240],
  double: [...RGB.block, 250],
};
/** Dot size in metres (≈ a vehicle), never smaller than this many pixels. */
export const STOP_RADIUS_M = 3;
export const STOP_MIN_PX = 3.5;
export const STOP_HALO: RGBA = [6, 18, 26, 230];

/**
 * Vehicle-class trail colours (categorical). Validated with the dataviz
 * palette validator on the map surface #0e1a20, all pairs: lightness, chroma,
 * normal-vision and contrast PASS; blue/magenta CVD ΔE 6.2 (protan) is in the
 * floor band, so width (vehicle size) and the labelled legend carry identity
 * too. Teal, amber, red and green stay reserved for status.
 */
export const CLASS_COLOR: Record<"lcv" | "goods3w" | "mcv" | "nonmotor", RGBA> = {
  lcv: [0x33, 0x8c, 0xed, 255],
  goods3w: [0xe7, 0x66, 0x24, 255],
  mcv: [0xd6, 0x5b, 0xd0, 255],
  nonmotor: [0xc9, 0xd3, 0xd6, 255],
};
export const CLASS_LABEL: Record<"lcv" | "goods3w" | "mcv" | "nonmotor", string> = {
  lcv: "Light commercial (LCV)",
  goods3w: "Goods three-wheeler",
  mcv: "Medium truck",
  nonmotor: "Cargo bike / handcart",
};
/** Trail width (px) by vehicle size: secondary encoding of class. */
export const CLASS_WIDTH_PX: Record<"lcv" | "goods3w" | "mcv" | "nonmotor", number> = {
  mcv: 5,
  lcv: 3.5,
  goods3w: 2.5,
  nonmotor: 1.75,
};
/** Trail length in simulated seconds (low-power shortens it). */
export const TRAIL_S = { normal: 150, lowPower: 45 };

/** Double-parking ripple: ring radius grows from base over the period while fading. */
export const RIPPLE = { baseM: 4, growM: 22, periodMs: 1600, minPx: 6, maxPx: 42 };
/** Searching (cruising) halo at the destination, slower amber pulse. */
export const SEARCH_HALO = { baseM: 6, growM: 10, periodMs: 2400 };

/** Background-traffic dots (modelled density, illustrative positions). */
export const TRAFFIC_DOT: RGBA = [200, 225, 230, 120];
export const TRAFFIC_RADIUS_PX = 1.6;
/** Low-power keeps this share of background particles. */
export const LOW_POWER_TRAFFIC_SCALE = 0.25;

/**
 * Day/night tint of the basemap (data layers are never tinted). Approximate
 * Bengaluru sun times (sunrise ≈ 06:25, sunset ≈ 17:55 in winter; varies
 * ±30 min over the year). The simulated day has no calendar date, so the tint
 * is ambient, not a claim about a particular day.
 */
export const SUN = { riseS: 6.4 * 3600, setS: 17.9 * 3600, twilightS: 45 * 60 };

/** Switch status colours for map layers (CSS variables are switched via html[data-palette]). */
export function setPalette(name: "standard" | "cvd") {
  const p = PALETTES[name];
  for (const k of ["flow", "stress", "block", "ok"] as const) RGB[k].splice(0, 3, ...p[k]);
  const set = (target: RGBA, src: RGB3) => target.splice(0, 3, ...src);
  set(BAY_COLOR.legalEmpty, RGB.flow);
  set(BAY_COLOR.legalOccupied, RGB.ok);
  set(STOP_COLOR.legal, RGB.ok);
  set(STOP_COLOR.footpath, RGB.stress);
  set(STOP_COLOR.double, RGB.block);
}
