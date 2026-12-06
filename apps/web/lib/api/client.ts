/**
 * Minimal typed fetch client for the KerbIQ API. Response types come from
 * the generated OpenAPI schema; errors carry the HTTP status and FastAPI
 * `detail` so the UI can explain what failed.
 */
import { authHeaders, useAuth } from "@/lib/auth/session";
import { API_URL } from "@/lib/env";
import type {
  BayOccupancyIntervals,
  DemoBundleResponse,
  EdgeSpeedsResponse,
  KerbResponse,
  NetworkResponse,
  PoisResponse,
  AblationResponse,
  BayProfileResponse,
  BusiestBaysResponse,
  DocResponse,
  ImpactResponse,
  CompareResponse,
  EconomicsResponse,
  ParetoResponse,
  RunCreateResponse,
  RunSummaryResponse,
  ScenarioDoc,
  ScenarioValidateResponse,
  RunDetailResponse,
  RunRecord,
  ScenariosListResponse,
  StopsResponse,
  StudyAreaResponse,
  TimeseriesResponse,
} from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
    readonly path: string,
  ) {
    super(`${detail} (HTTP ${status} on ${path})`);
    this.name = "ApiError";
  }
}

/** Same rule as scripts/export_demo_bundle.py: offline snapshot file for an API path. */
export const bundleKey = (path: string) => path.replace(/^\//, "").replace(/[^A-Za-z0-9._-]/g, "_");

/** True once a request had to be served from the offline demo bundle. */
export let usingOfflineBundle = false;
const offlineListeners = new Set<() => void>();
export const onOfflineBundle = (f: () => void) => {
  offlineListeners.add(f);
  return () => offlineListeners.delete(f);
};

/** GETs fall back to the snapshot in public/demo-bundle when the API is unreachable. */
async function fromBundle<T>(path: string): Promise<T | null> {
  try {
    const r = await fetch(`/demo-bundle/${bundleKey(path)}.json`);
    if (!r.ok) return null;
    if (!usingOfflineBundle) {
      usingOfflineBundle = true;
      offlineListeners.forEach((f) => f());
    }
    return (await r.json()) as T;
  } catch {
    return null;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "content-type": "application/json", ...authHeaders(), ...init?.headers },
    });
  } catch {
    if (!init?.method || init.method === "GET") {
      const snap = await fromBundle<T>(path);
      if (snap !== null) return snap;
    }
    throw new ApiError(0, `Can't reach the simulation API at ${API_URL}. Start it with \`make dev\``, path);
  }
  if (res.status === 401) {
    useAuth.getState().unauthorized();
    throw new ApiError(401, "Your session has ended. Sign in again.", path);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body: unknown = await res.json();
      if (body && typeof body === "object" && "detail" in body) detail = String(body.detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail, path);
  }
  return (await res.json()) as T;
}

const enc = encodeURIComponent;

export const api = {
  network: () => request<NetworkResponse>("/network"),
  kerb: () => request<KerbResponse>("/kerb"),
  pois: () => request<PoisResponse>("/pois"),
  demo: () => request<DemoBundleResponse>("/demo"),
  studyArea: () => request<StudyAreaResponse>("/study-area"),
  scenarios: () => request<ScenariosListResponse>("/scenarios"),
  runs: () => request<RunRecord[]>("/runs"),
  run: (id: string) => request<RunDetailResponse>(`/runs/${enc(id)}`),
  timeseries: (id: string) => request<TimeseriesResponse>(`/runs/${enc(id)}/timeseries`),
  edgeSpeeds: (id: string) => request<EdgeSpeedsResponse>(`/runs/${enc(id)}/edge-speeds`),
  stops: (id: string) => request<StopsResponse>(`/runs/${enc(id)}/stops`),
  bayOccupancy: (id: string) => request<BayOccupancyIntervals>(`/runs/${enc(id)}/bay-occupancy`),
  createRun: (scenarioName: string, seeds: number[] = [1]) =>
    request<RunCreateResponse>("/runs", {
      method: "POST",
      body: JSON.stringify({ scenario_name: scenarioName, seeds }),
    }),
  createRunFromScenario: (scenario: ScenarioDoc, seeds: number[]) =>
    request<RunCreateResponse>("/runs", { method: "POST", body: JSON.stringify({ scenario, seeds }) }),
  scenario: (name: string) => request<ScenarioDoc>(`/scenarios/${enc(name)}`),
  validateScenario: (body: { scenario?: ScenarioDoc; yaml_text?: string }) =>
    request<ScenarioValidateResponse>("/scenarios/validate", { method: "POST", body: JSON.stringify(body) }),
  summary: (id: string) => request<RunSummaryResponse>(`/runs/${enc(id)}/summary`),
  compare: (a: string, b: string) => request<CompareResponse>(`/compare?a=${enc(a)}&b=${enc(b)}`),
  economics: () => request<EconomicsResponse>("/economics"),
  pareto: () => request<ParetoResponse>("/demo/pareto"),
  ablation: () => request<AblationResponse>("/demo/ablation"),
  bayProfile: (run: string, bay: string) => request<BayProfileResponse>(`/runs/${enc(run)}/bays/${enc(bay)}/profile`),
  busiest: (run: string, limit = 12) => request<BusiestBaysResponse>(`/runs/${enc(run)}/bays-busiest?limit=${limit}`),
  impact: (a: string, b: string) => request<ImpactResponse>(`/impact?a=${enc(a)}&b=${enc(b)}`),
  doc: (name: "assumptions" | "validation") => request<DocResponse>(`/docs/${name}`),
};
