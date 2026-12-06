"use client";
/**
 * Full-bleed MapLibre basemap with a deck.gl overlay (interleaved, so deck
 * layers share the WebGL context and depth buffer with the 3D buildings).
 */
import { MapboxOverlay } from "@deck.gl/mapbox";
import type { PickingInfo } from "@deck.gl/core";
import type { Map as MlMap } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import { useReducedMotion } from "framer-motion";
import { presetById, zoomForWidth } from "@/lib/map/camera";
import { baysLayer, poisLayer, roadsLayer, stopsLayer, studyAreaLayer } from "@/lib/map/layers";
import { joinCameraGroup } from "@/lib/map/cameraSync";
import { applyDayNight, resetDayNight } from "@/lib/map/daynight";
import { ReplayAnimator } from "@/lib/replay/animator";
import { useReplay } from "@/lib/replay/ReplayProvider";
import { playhead } from "@/lib/store/playhead";
import { useActiveStops, useBin, useOccupancy } from "@/lib/replay/live";
import { useUi } from "@/lib/store/ui";
import { createBasemap, isOfflineStyle } from "./basemap";
import { tooltipFor } from "./tooltip";

declare global {
  interface Window {
    /** Test/perf hook (Playwright). Not used by the app itself. */
    __kerbiq?: { map: MlMap; overlay: MapboxOverlay; animator: ReplayAnimator; ready: () => boolean };
    /** All mounted maps (Compare mounts two). */
    __kerbiqMaps?: MlMap[];
  }
}

export function MapCanvas({
  onStatus,
  syncGroup,
  label = "3D map of the Commercial Street study area",
}: {
  onStatus?: (s: "loading" | "ready" | "error" | "offline", msg?: string) => void;
  /** Maps sharing a group keep identical cameras (Compare). */
  syncGroup?: string;
  label?: string;
}) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MlMap | null>(null);
  const overlayRef = useRef<MapboxOverlay | null>(null);
  const animatorRef = useRef<ReplayAnimator | null>(null);
  const [ready, setReady] = useState(false);
  const reduced = useReducedMotion() ?? false;
  // Latest status callback, read by map event handlers registered once at mount.
  const onStatusRef = useRef(onStatus);
  useEffect(() => {
    onStatusRef.current = onStatus;
  }, [onStatus]);

  const { roads, bays, pois, speeds, occupancy, timeseries, studyArea, stops, trips, searches } = useReplay();
  const layersOn = useUi((s) => s.layers);
  const lowPower = useUi((s) => s.lowPower);
  const cvd = useUi((s) => s.cvdPalette); // rebuild colour attributes on palette change
  const camera = useUi((s) => s.camera);
  const cameraNonce = useUi((s) => s.cameraNonce);

  const nBins = speeds?.nBins ?? timeseries?.bins.length ?? 0;
  const bin = useBin(speeds?.start ?? 0, speeds?.binS ?? 300, nBins);
  const { tracker, sig } = useOccupancy(occupancy, bays?.length ?? 0);
  const empty = useMemo(() => new Uint8Array(bays?.length ?? 0), [bays]);
  const active = useActiveStops(stops);

  // Mount basemap + overlay once.
  useEffect(() => {
    if (!container.current) return;
    onStatusRef.current?.("loading");
    const map = createBasemap(container.current);
    const overlay = new MapboxOverlay({ interleaved: true, layers: [] });
    map.addControl(overlay);
    const animator = new ReplayAnimator(overlay);
    animator.start();
    animatorRef.current = animator;
    map.on("style.load", () => {
      if (isOfflineStyle(map)) onStatusRef.current?.("offline");
      resetDayNight();
      applyDayNight(map, playhead.getState().t);
    });
    const offTint = playhead.subscribe((s) => {
      if (map.isStyleLoaded()) applyDayNight(map, s.t);
    });
    map.once("load", () => {
      setReady(true);
      onStatusRef.current?.(isOfflineStyle(map) ? "offline" : "ready");
    });
    map.on("error", (e) => {
      // Tile/style fetch failures: the basemap is decorative, the data layers still work.
      const msg = e.error instanceof Error ? e.error.message : "Basemap failed to load";
      if (!map.isStyleLoaded() && !isOfflineStyle(map)) onStatusRef.current?.("loading", msg);
    });
    mapRef.current = map;
    overlayRef.current = overlay;
    window.__kerbiq = { map, overlay, animator, ready: () => map.loaded() };
    window.__kerbiqMaps = [...(window.__kerbiqMaps ?? []), map];
    return () => {
      window.__kerbiqMaps = (window.__kerbiqMaps ?? []).filter((m) => m !== map);
      offTint();
      animator.stop();
      animatorRef.current = null;
      delete window.__kerbiq;
      overlay.finalize();
      map.remove();
      mapRef.current = null;
      overlayRef.current = null;
    };
  }, []);

  // Shared camera (Compare): join once the map is ready.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || !syncGroup) return;
    return joinCameraGroup(syncGroup, map);
  }, [ready, syncGroup]);

  // Camera presets.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const p = presetById(camera);
    const opts = { center: p.center, zoom: zoomForWidth(p.zoom, map.getContainer().clientWidth), pitch: p.pitch, bearing: p.bearing };
    if (reduced) map.jumpTo(opts);
    else map.flyTo({ ...opts, duration: 1800, curve: 1.3, essential: false });
  }, [camera, cameraNonce, ready, reduced]);

  // Layers: rebuilt only when data, visibility, bin or occupancy change.
  const layers = useMemo(() => {
    const out = [];
    if (studyArea?.length) out.push(studyAreaLayer(studyArea));
    if (roads) out.push(roadsLayer(roads, speeds, bin, layersOn.roads, cvd));
    if (bays) out.push(baysLayer(bays, tracker?.counts ?? empty, tracker ? sig : -1, layersOn.bays, !reduced, cvd));
    if (pois) out.push(poisLayer(pois, layersOn.pois));
    if (stops) out.push(stopsLayer(stops, active.ids, layersOn.stops, cvd));
    return out;
  }, [cvd, studyArea, roads, bays, pois, stops, active, speeds, bin, tracker, sig, empty, layersOn, reduced]);

  // Tooltip reads the latest values through a ref (synced after render), so it never forces a layer rebuild.
  const tipCtx = useRef({ speeds, bin, counts: tracker?.counts ?? empty, stops });
  useEffect(() => {
    tipCtx.current = { speeds, bin, counts: tracker?.counts ?? empty, stops };
  }, [speeds, bin, tracker, empty, stops]);

  // Static layers go to the animator, which composes them with per-frame layers.
  useEffect(() => {
    animatorRef.current?.setStatic(layers);
  }, [layers]);

  useEffect(() => {
    animatorRef.current?.setInput({
      trips,
      stops,
      searches,
      roads,
      speeds,
      show: { trips: layersOn.trips, stops: layersOn.stops, traffic: layersOn.traffic },
      lowPower,
      reducedMotion: reduced,
    });
  }, [trips, stops, searches, roads, speeds, layersOn, lowPower, reduced]);

  useEffect(() => {
    overlayRef.current?.setProps({
      getTooltip: (info: PickingInfo) => tooltipFor(info, tipCtx.current),
      // Clicking a kerb bay opens the Kerb Inspector.
      onClick: (info: PickingInfo) => {
        if (info.layer?.id === "bays" && info.object) useUi.getState().inspect((info.object as { id: string }).id);
      },
      getCursor: ({ isHovering }: { isHovering: boolean }) => (isHovering ? "pointer" : "grab"),
    });
  }, []);

  return (
    // Outer box positions; MapLibre's own CSS sets the inner container to position: relative.
    <div className="absolute inset-0">
      <div
        ref={container}
        className="h-full w-full"
        data-testid="map"
        role="region"
        aria-label={label}
      />
    </div>
  );
}
