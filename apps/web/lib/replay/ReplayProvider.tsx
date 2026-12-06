"use client";
/**
 * Loads the static study-area layers and the selected run's outputs, derives
 * render-ready arrays once, and shares them with the map, KPI panel and
 * timeline. Nothing here is synthesised: every value comes from the API.
 */
import { createContext, useContext, useEffect, useMemo, type ReactNode } from "react";
import { useKerb, useNetwork, usePois, useRun, useRunOutputs, useStudyArea } from "@/lib/api/hooks";
import type { RunDetailResponse, TimeseriesResponse } from "@/lib/api/types";
import {
  deriveBays,
  deriveOccupancy,
  derivePois,
  deriveRoads,
  deriveSpeedMatrix,
  deriveStops,
  studyCircle,
  type BayDatum,
  type OccupancyIndex,
  type PoiDatum,
  type RoadDatum,
  type SpeedMatrix,
  type StopIndex,
  type LngLat,
} from "@/lib/map/derive";
import { setWindow } from "@/lib/store/playhead";
import type { TripsBinary } from "./decode";
import { searchIntervals, type SearchIntervals } from "./searches";
import { useTrips } from "./useTrips";
import { useUi } from "@/lib/store/ui";

export interface Replay {
  roads: RoadDatum[] | null;
  bays: BayDatum[] | null;
  pois: PoiDatum[] | null;
  studyArea: LngLat[] | null;
  staticError: Error | null;
  retryStatic: () => void;

  runId: string | null;
  run: RunDetailResponse | null;
  runError: Error | null;
  runLoading: boolean;
  timeseries: TimeseriesResponse | null;
  speeds: SpeedMatrix | null;
  speedsError: Error | null;
  occupancy: OccupancyIndex | null;
  stops: StopIndex | null;
  trips: TripsBinary | null;
  tripsError: string | null;
  searches: SearchIntervals | null;
  outputsLoading: boolean;
  outputsError: Error | null;
  retryRun: () => void;
}

const Ctx = createContext<Replay | null>(null);

/**
 * `runId` overrides the globally selected run (Compare mounts two providers).
 * `controlsWindow` = false stops this instance from resetting the shared
 * playhead window (the second Compare pane follows the first).
 */
export function ReplayProvider({
  children,
  runId: runIdProp,
  controlsWindow = true,
}: {
  children: ReactNode;
  runId?: string | null;
  controlsWindow?: boolean;
}) {
  const selected = useUi((s) => s.runId);
  const runId = runIdProp === undefined ? selected : runIdProp;
  const net = useNetwork();
  const kerb = useKerb();
  const poi = usePois();
  const run = useRun(runId);
  const completed = run.data?.status === "completed";
  const { ts, speeds, occ, stops } = useRunOutputs(runId, completed);
  const area = useStudyArea();
  const studyArea = useMemo(
    () => (area.data ? studyCircle(area.data.centre_lon, area.data.centre_lat, area.data.radius_m) : null),
    [area.data],
  );
  const stopIdx = useMemo(() => (stops.data ? deriveStops(stops.data) : null), [stops.data]);
  const dayStart = ts.data?.bins[0]?.bin_start_s ?? null;
  const tripsState = useTrips(completed ? runId : null, dayStart);
  const searches = useMemo(
    () => (tripsState.trips && stopIdx ? searchIntervals(tripsState.trips, stopIdx) : null),
    [tripsState.trips, stopIdx],
  );

  const roads = useMemo(() => (net.data ? deriveRoads(net.data) : null), [net.data]);
  const bays = useMemo(() => (kerb.data ? deriveBays(kerb.data) : null), [kerb.data]);
  const pois = useMemo(() => (poi.data ? derivePois(poi.data) : null), [poi.data]);
  const speedM = useMemo(
    () => (roads && speeds.data ? deriveSpeedMatrix(roads, speeds.data) : null),
    [roads, speeds.data],
  );
  const occIdx = useMemo(
    () => (bays && occ.data ? deriveOccupancy(bays, occ.data) : null),
    [bays, occ.data],
  );

  // The playhead window follows the run's own simulated day.
  useEffect(() => {
    if (occ.data && controlsWindow) setWindow(occ.data.sim_start_s, occ.data.sim_end_s);
  }, [occ.data, controlsWindow]);

  const value = useMemo<Replay>(() => {
    const staticErr = net.error ?? kerb.error ?? poi.error ?? null;
    return {
      roads,
      bays,
      pois,
      studyArea,
      staticError: staticErr,
      retryStatic: () => {
        if (net.error) void net.refetch();
        if (kerb.error) void kerb.refetch();
        if (poi.error) void poi.refetch();
      },
      runId,
      run: run.data ?? null,
      runError: run.error ?? (run.data?.status === "failed" ? new Error(run.data.error ?? "Run failed") : null),
      runLoading: runId !== null && (run.isPending || (!!run.data && !["completed", "failed"].includes(run.data.status))),
      timeseries: ts.data ?? null,
      speeds: speedM,
      speedsError: speeds.error ?? null,
      occupancy: occIdx,
      stops: stopIdx,
      trips: tripsState.trips,
      tripsError: tripsState.error,
      searches,
      outputsLoading: completed && (ts.isPending || occ.isPending || speeds.isPending || stops.isPending),
      outputsError: ts.error ?? occ.error ?? stops.error ?? null,
      retryRun: () => {
        void run.refetch();
        if (ts.error) void ts.refetch();
        if (occ.error) void occ.refetch();
        if (speeds.error) void speeds.refetch();
        if (stops.error) void stops.refetch();
      },
    };
  }, [roads, bays, pois, studyArea, net, kerb, poi, runId, run, ts, speedM, speeds, occIdx, occ, stopIdx, stops, tripsState, searches, completed]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useReplay(): Replay {
  const v = useContext(Ctx);
  if (!v) throw new Error("useReplay must be used inside <ReplayProvider>");
  return v;
}
