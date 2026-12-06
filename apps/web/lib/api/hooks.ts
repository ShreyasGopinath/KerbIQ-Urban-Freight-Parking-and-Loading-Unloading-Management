"use client";
/**
 * TanStack Query hooks. Static study-area layers never go stale within a
 * session; completed run outputs are immutable, so they are cached forever too.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { RunDetailResponse } from "./types";

const forever = { staleTime: Infinity, gcTime: Infinity } as const;

export const qk = {
  network: ["network"] as const,
  kerb: ["kerb"] as const,
  pois: ["pois"] as const,
  demo: ["demo"] as const,
  studyArea: ["study-area"] as const,
  scenarios: ["scenarios"] as const,
  runs: ["runs"] as const,
  run: (id: string) => ["run", id] as const,
  timeseries: (id: string) => ["timeseries", id] as const,
  edgeSpeeds: (id: string) => ["edge-speeds", id] as const,
  bayOccupancy: (id: string) => ["bay-occupancy", id] as const,
  stops: (id: string) => ["stops", id] as const,
};

export const useNetwork = () => useQuery({ queryKey: qk.network, queryFn: api.network, ...forever });
export const useKerb = () => useQuery({ queryKey: qk.kerb, queryFn: api.kerb, ...forever });
export const usePois = () => useQuery({ queryKey: qk.pois, queryFn: api.pois, ...forever });
export const useStudyArea = () => useQuery({ queryKey: qk.studyArea, queryFn: api.studyArea, ...forever });
export const useDemo = () => useQuery({ queryKey: qk.demo, queryFn: api.demo, staleTime: 60_000 });
export const useScenarios = () =>
  useQuery({ queryKey: qk.scenarios, queryFn: api.scenarios, staleTime: 60_000 });
export const useRuns = () => useQuery({ queryKey: qk.runs, queryFn: api.runs, staleTime: 5_000 });

const isDone = (d: RunDetailResponse | undefined) =>
  d?.status === "completed" || d?.status === "failed";

/** Run detail; polls every second while the run is queued or running. */
export function useRun(id: string | null) {
  return useQuery({
    queryKey: qk.run(id ?? ""),
    queryFn: () => api.run(id!),
    enabled: id !== null,
    refetchInterval: (q) => (isDone(q.state.data) ? false : 1000),
    staleTime: (q) => (isDone(q.state.data) ? Infinity : 0),
  });
}

/** Outputs are only fetched once the run has completed. */
export function useRunOutputs(id: string | null, completed: boolean) {
  const enabled = id !== null && completed;
  const ts = useQuery({ queryKey: qk.timeseries(id ?? ""), queryFn: () => api.timeseries(id!), enabled, ...forever });
  const speeds = useQuery({ queryKey: qk.edgeSpeeds(id ?? ""), queryFn: () => api.edgeSpeeds(id!), enabled, ...forever, retry: false });
  const occ = useQuery({ queryKey: qk.bayOccupancy(id ?? ""), queryFn: () => api.bayOccupancy(id!), enabled, ...forever });
  const stops = useQuery({ queryKey: qk.stops(id ?? ""), queryFn: () => api.stops(id!), enabled, ...forever });
  return { ts, speeds, occ, stops };
}

export function useCreateRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (scenario: string) => api.createRun(scenario),
    onSuccess: () => qc.invalidateQueries({ queryKey: qk.runs }),
  });
}

export const useRunSummary = (id: string | null) =>
  useQuery({ queryKey: ["summary", id], queryFn: () => api.summary(id!), enabled: id !== null, staleTime: 10_000 });
export const useCompare = (a: string | null, b: string | null) =>
  useQuery({ queryKey: ["compare", a, b], queryFn: () => api.compare(a!, b!), enabled: !!a && !!b && a !== b, ...forever });
export const useEconomics = () => useQuery({ queryKey: ["economics"], queryFn: api.economics, ...forever });
export const usePareto = () => useQuery({ queryKey: ["pareto"], queryFn: api.pareto, staleTime: 60_000, retry: false });
export const useAblation = () => useQuery({ queryKey: ["ablation"], queryFn: api.ablation, staleTime: 60_000, retry: false });
