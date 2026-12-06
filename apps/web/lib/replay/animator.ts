/**
 * Per-frame replay renderer, deliberately outside React.
 *
 * React builds the *static* layers (roads, bays, stops, POIs) only when data,
 * visibility or the 5-minute bin change. This loop composes them with the
 * *dynamic* layers (trails, vehicle heads, ripples, halos, background traffic)
 * on every animation frame and hands the list to deck.gl via setProps. Dynamic
 * layers keep stable ids and stable data references where possible, so deck
 * only updates uniforms (currentTime, radiusScale, opacity) or a few small
 * attributes per frame.
 */
import type { Layer } from "@deck.gl/core";
import { TripsLayer } from "@deck.gl/geo-layers";
import { ScatterplotLayer } from "@deck.gl/layers";
import type { MapboxOverlay } from "@deck.gl/mapbox";
import type { RoadDatum, SpeedMatrix, StopIndex } from "@/lib/map/derive";
import { STOP_MODES } from "@/lib/map/derive";
import {
  CLASS_COLOR,
  CLASS_WIDTH_PX,
  LOW_POWER_TRAFFIC_SCALE,
  RGB,
  RIPPLE,
  SEARCH_HALO,
  TRAFFIC_DOT,
  TRAFFIC_RADIUS_PX,
  TRAIL_S,
} from "@/lib/map/visual";
import { playhead } from "@/lib/store/playhead";
import { binIndex } from "@/lib/time";
import { CLASS_GROUPS, type TripsBinary } from "./decode";
import { particlePosition, particlesForBin, roadGeometry, type Particle, type RoadGeometry } from "./particles";

export interface AnimatorInput {
  trips: TripsBinary | null;
  stops: StopIndex | null;
  /** Searching intervals [start, end) at a position (from trajectories + stops). */
  searches: { start: Float64Array; end: Float64Array; position: [number, number][] } | null;
  roads: RoadDatum[] | null;
  speeds: SpeedMatrix | null;
  show: { trips: boolean; stops: boolean; traffic: boolean };
  lowPower: boolean;
  reducedMotion: boolean;
}

const DP = STOP_MODES.indexOf("double");

export class ReplayAnimator {
  private raf = 0;
  private staticLayers: Layer[] = [];
  private input: AnimatorInput | null = null;
  private dirty = true;
  private lastT = Number.NaN;
  // Derived, rebuilt only when inputs change.
  private tripAttrs: { colors: Uint8Array; widths: Float32Array } | null = null;
  private geo: RoadGeometry | null = null;
  private particles: Particle[] = [];
  private particleKey = "";
  private particleXY = new Float64Array(0);
  private dpIds: number[] = [];
  private dpSig = "";
  private searchIds: number[] = [];
  private searchSig = "";
  private headIdx: number[] = [];
  private headXY = new Float64Array(0);
  private headColor = new Uint8Array(0);
  /** Frames drawn, for tests/diagnostics. */
  frames = 0;

  constructor(private readonly overlay: MapboxOverlay) {}

  start() {
    if (this.raf) return;
    const tick = (now: number) => {
      this.frame(now);
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }

  stop() {
    cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  setStatic(layers: Layer[]) {
    this.staticLayers = layers;
    this.dirty = true;
  }

  setInput(input: AnimatorInput) {
    const prev = this.input;
    this.input = input;
    if (!prev || prev.trips !== input.trips) this.tripAttrs = input.trips ? tripVertexAttrs(input.trips) : null;
    if (!prev || prev.roads !== input.roads) {
      this.geo = input.roads ? roadGeometry(input.roads) : null;
      this.particleKey = "";
    }
    if (!prev || prev.lowPower !== input.lowPower || prev.speeds !== input.speeds) this.particleKey = "";
    this.dirty = true;
  }

  private frame(now: number) {
    const inp = this.input;
    const t = playhead.getState().t;
    const animating =
      !!inp && !inp.reducedMotion && !inp.lowPower && inp.show.stops && (this.dpIds.length > 0 || this.searchIds.length > 0);
    if (!this.dirty && t === this.lastT && !animating) return;
    this.dirty = false;
    this.lastT = t;
    this.frames++;
    const dynamic = inp ? this.dynamicLayers(inp, t, now) : [];
    this.overlay.setProps({ layers: [...this.staticLayers, ...dynamic] });
  }

  private dynamicLayers(inp: AnimatorInput, t: number, now: number): Layer[] {
    const out: Layer[] = [];
    const pulse = !inp.reducedMotion && !inp.lowPower;

    // Background traffic (under trails).
    if (inp.show.traffic && inp.roads && inp.speeds?.flows && this.geo) {
      const s = inp.speeds;
      const flows = s.flows!;
      const bin = binIndex(t, s.start, s.binS, s.nBins);
      const key = `${bin}|${inp.lowPower}`;
      if (key !== this.particleKey) {
        this.particles = particlesForBin(inp.roads, this.geo, s, flows, bin, inp.lowPower ? LOW_POWER_TRAFFIC_SCALE : 1);
        this.particleXY = new Float64Array(this.particles.length * 2);
        this.particleKey = key;
      }
      const roads = inp.roads;
      for (let i = 0; i < this.particles.length; i++) {
        const p = this.particles[i];
        const ratio = s.ratios[p.road * s.nBins + bin];
        const v = roads[p.road].freeFlowKmh * (Number.isNaN(ratio) ? 1 : ratio);
        const [x, y] = particlePosition(p, t, roads, this.geo, v);
        this.particleXY[2 * i] = x;
        this.particleXY[2 * i + 1] = y;
      }
      out.push(
        new ScatterplotLayer({
          id: "traffic",
          data: { length: this.particles.length, attributes: { getPosition: { value: this.particleXY, size: 2 } } },
          getFillColor: TRAFFIC_DOT,
          radiusUnits: "pixels",
          getRadius: TRAFFIC_RADIUS_PX,
          pickable: false,
          parameters: { depthWriteEnabled: false },
          updateTriggers: { getPosition: t },
        }),
      );
    }

    // Vehicle trails + heads.
    if (inp.show.trips && inp.trips && this.tripAttrs) {
      const b = inp.trips;
      const rel = t - b.dayStart;
      out.push(
        new TripsLayer({
          id: "trips",
          data: {
            length: b.length,
            startIndices: b.startIndices,
            attributes: {
              getPath: { value: b.positions, size: 2 },
              getTimestamps: { value: b.timestamps, size: 1 },
              getColor: { value: this.tripAttrs.colors, size: 4, normalized: true },
              getWidth: { value: this.tripAttrs.widths, size: 1 },
            },
          },
          _pathType: "open",
          currentTime: rel,
          trailLength: inp.lowPower ? TRAIL_S.lowPower : TRAIL_S.normal,
          fadeTrail: true,
          widthUnits: "pixels",
          widthMinPixels: 1,
          capRounded: true,
          jointRounded: true,
          pickable: false,
          parameters: { depthWriteEnabled: false },
        }),
      );
      this.updateHeads(b, rel);
      out.push(
        new ScatterplotLayer({
          id: "trip-heads",
          data: {
            length: this.headIdx.length,
            attributes: {
              getPosition: { value: this.headXY, size: 2 },
              getFillColor: { value: this.headColor, size: 4, normalized: true },
            },
          },
          radiusUnits: "pixels",
          getRadius: 3.5,
          stroked: true,
          getLineColor: [6, 18, 26, 230],
          lineWidthMinPixels: 1,
          pickable: false,
          parameters: { depthWriteEnabled: false, depthCompare: "always" },
          updateTriggers: { getPosition: t },
        }),
      );
    }

    // Double-parking ripples and searching halos.
    if (inp.show.stops && inp.stops) {
      this.updateDoubleParked(inp.stops, t);
      const stops = inp.stops;
      const rings = pulse ? [0, 0.5] : [-1];
      rings.forEach((offset, k) => {
        const phase = offset < 0 ? 0.35 : ((now / RIPPLE.periodMs + offset) % 1 + 1) % 1;
        out.push(
          new ScatterplotLayer<number>({
            id: `dp-ripple-${k}`,
            data: this.dpIds,
            getPosition: (i) => stops.position[i],
            getRadius: RIPPLE.baseM,
            radiusScale: 1 + (RIPPLE.growM / RIPPLE.baseM) * phase,
            radiusUnits: "meters",
            radiusMinPixels: RIPPLE.minPx,
            radiusMaxPixels: RIPPLE.maxPx,
            filled: false,
            stroked: true,
            getLineColor: [...RGB.block, 255],
            lineWidthMinPixels: 2,
            opacity: offset < 0 ? 0.9 : 1 - phase,
            pickable: false,
            parameters: { depthWriteEnabled: false, depthCompare: "always" },
          }),
        );
      });
    }
    if (inp.show.stops && inp.searches) {
      const sr = inp.searches;
      this.updateSearches(sr, t);
      const phase = pulse ? (now / SEARCH_HALO.periodMs) % 1 : 0.4;
      out.push(
        new ScatterplotLayer<number>({
          id: "search-halo",
          data: this.searchIds,
          getPosition: (i) => sr.position[i],
          getRadius: SEARCH_HALO.baseM,
          radiusScale: 1 + (SEARCH_HALO.growM / SEARCH_HALO.baseM) * phase,
          radiusUnits: "meters",
          radiusMinPixels: 5,
          filled: false,
          stroked: true,
          getLineColor: [...RGB.stress, 255],
          lineWidthMinPixels: 2,
          opacity: pulse ? 1 - 0.7 * phase : 0.9,
          pickable: false,
          parameters: { depthWriteEnabled: false, depthCompare: "always" },
        }),
      );
    }
    return out;
  }

  /** Interpolated head position of every trip active at rel (s since dayStart). */
  private updateHeads(b: TripsBinary, rel: number) {
    const idx: number[] = [];
    for (let p = 0; p < b.length; p++) if (b.tStart[p] <= rel && b.tEnd[p] > rel) idx.push(p);
    if (this.headXY.length !== idx.length * 2) {
      this.headXY = new Float64Array(idx.length * 2);
      this.headColor = new Uint8Array(idx.length * 4);
    }
    idx.forEach((p, j) => {
      const s = b.startIndices[p];
      const e = p + 1 < b.length ? b.startIndices[p + 1] : b.timestamps.length;
      let k = s + 1;
      while (k < e - 1 && b.timestamps[k] <= rel) k++;
      const t0 = b.timestamps[k - 1];
      const t1 = b.timestamps[k];
      const f = t1 > t0 ? Math.min(1, Math.max(0, (rel - t0) / (t1 - t0))) : 0;
      this.headXY[2 * j] = b.positions[2 * (k - 1)] + (b.positions[2 * k] - b.positions[2 * (k - 1)]) * f;
      this.headXY[2 * j + 1] = b.positions[2 * (k - 1) + 1] + (b.positions[2 * k + 1] - b.positions[2 * (k - 1) + 1]) * f;
      const c = CLASS_COLOR[CLASS_GROUPS[b.group[s]]];
      this.headColor.set(c, 4 * j);
    });
    this.headIdx = idx;
  }

  private updateDoubleParked(st: StopIndex, t: number) {
    const ids: number[] = [];
    for (let i = 0; i < st.n; i++) {
      if (st.start[i] > t) break;
      if (st.end[i] > t && st.mode[i] === DP) ids.push(i);
    }
    const sig = ids.join(",");
    if (sig !== this.dpSig) {
      this.dpIds = ids; // new reference only when the set changes
      this.dpSig = sig;
    }
  }

  private updateSearches(sr: NonNullable<AnimatorInput["searches"]>, t: number) {
    const ids: number[] = [];
    for (let i = 0; i < sr.start.length; i++) if (sr.start[i] <= t && sr.end[i] > t) ids.push(i);
    const sig = ids.join(",");
    if (sig !== this.searchSig) {
      this.searchIds = ids;
      this.searchSig = sig;
    }
  }

  /** Diagnostics for tests: counts drawn in the last frame. */
  stats() {
    return {
      frames: this.frames,
      activeTrips: this.headIdx.length,
      doubleParked: this.dpIds.length,
      searching: this.searchIds.length,
      particles: this.particles.length,
    };
  }
}

function tripVertexAttrs(b: TripsBinary) {
  const n = b.timestamps.length;
  const colors = new Uint8Array(n * 4);
  const widths = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const g = CLASS_GROUPS[b.group[i]];
    colors.set(CLASS_COLOR[g], 4 * i);
    widths[i] = CLASS_WIDTH_PX[g];
  }
  return { colors, widths };
}
