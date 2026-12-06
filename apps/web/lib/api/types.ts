/**
 * Aliases over the generated OpenAPI types (lib/api-types.ts, `make types`).
 * Never hand-edit payload shapes here: change the Pydantic schema and regenerate.
 */
import type { components } from "@/lib/api-types";

type S = components["schemas"];

export type NetworkResponse = S["NetworkResponse"];
export type EdgeFeature = S["EdgeFeature"];
export type KerbResponse = S["KerbResponse"];
export type BayFeature = S["BayFeature"];
export type PoisResponse = S["PoisResponse"];
export type PoiFeature = S["PoiFeature"];
export type DemoBundleResponse = S["DemoBundleResponse"];
export type RunRecord = S["RunRecord"];
export type RunDetailResponse = S["RunDetailResponse"];
export type RunKpis = S["RunKpis"];
export type RunCreateResponse = S["RunCreateResponse"];
export type ScenariosListResponse = S["ScenariosListResponse"];
export type ScenarioSummary = S["ScenarioSummary"];
export type TimeseriesResponse = S["TimeseriesResponse"];
export type TimeseriesBin = S["TimeseriesBin"];
export type EdgeSpeedsResponse = S["EdgeSpeedsResponse"];
export type BayOccupancyIntervals = S["BayOccupancyIntervals"];
export type RunStatus = RunRecord["status"];
export type StopsResponse = S["StopsResponse"];
export type StopMode = StopsResponse["mode"][number];
export type StudyAreaResponse = S["StudyAreaResponse"];
export type RunSummaryResponse = S["RunSummaryResponse"];
export type KpiStat = S["KpiStat"];
export type CompareResponse = S["CompareResponse"];
export type CompareKpi = S["CompareKpi"];
export type EconomicsResponse = S["EconomicsResponse"];
export type ParetoResponse = S["ParetoResponse"];
export type ParetoTrial = S["ParetoTrial"];
export type AblationResponse = S["AblationResponse"];
export type ScenarioValidateResponse = S["ScenarioValidateResponse"];
/** Full scenario document (Pydantic model dump), as edited by the builder. */
export type ScenarioDoc = {
  name: string;
  description?: string;
  policy?: string;
  policies: { type: string; params: Record<string, unknown> }[];
  enforcement?: Record<string, unknown> | null;
  params_override?: Record<string, unknown>;
  bay_overrides?: { bay_id: string; legal_flag?: 0 | 1 | null; allowed_classes?: string[] | null; price_per_hour?: number | null }[];
};
export type BayProfileResponse = S["BayProfileResponse"];
export type BusiestBaysResponse = S["BusiestBaysResponse"];
export type ImpactResponse = S["ImpactResponse"];
export type ImpactMetric = S["ImpactMetric"];
export type DocResponse = S["DocResponse"];
