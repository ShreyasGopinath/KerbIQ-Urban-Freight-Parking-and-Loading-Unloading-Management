/**
 * Demo Mode script (public/demo/script.json) and caption templating.
 *
 * Templates: {{source.path|format}} where source is
 *   run:<id>            -> GET /runs/<id>
 *   impact:<a>:<b>      -> GET /impact?a=&b=
 *   pareto              -> GET /demo/pareto (+ n_pareto)
 *   ablation            -> GET /demo/ablation
 * and format is a decimal count (0, 1, 2), "pct" (fraction -> %), or "pp"
 * (fraction -> percentage points). Values come from the API, or from the
 * offline demo bundle when the API is unreachable; unresolved values render
 * as "n/a" rather than a guess.
 */
import { api } from "@/lib/api/client";

export type CameraKey = { center: [number, number]; zoom: number; pitch: number; bearing: number; durationMs: number };

export type DemoAction =
  | { type: "loadRun"; runId: string; scenario: string }
  | { type: "seek"; t: number }
  | { type: "rate"; rate: number }
  | { type: "play" }
  | { type: "pause" }
  | { type: "cameraPath"; keyframes: CameraKey[] }
  | { type: "labPreset"; name: string }
  | { type: "highlight"; testId: string };

export interface DemoStep {
  id: string;
  route: string;
  durationMs: number;
  caption: { title: string; body: string };
  actions: DemoAction[];
  copilot?: { question: string; figures: { label: string; template: string }[] };
}

export interface DemoScript {
  version: number;
  title: string;
  steps: DemoStep[];
}

export async function loadScript(): Promise<DemoScript> {
  const r = await fetch("/demo/script.json");
  if (!r.ok) throw new Error(`Demo script missing (HTTP ${r.status})`);
  return (await r.json()) as DemoScript;
}

const TEMPLATE = /\{\{\s*([^}|]+?)\s*(?:\|\s*([^}]+?)\s*)?\}\}/g;

async function source(spec: string): Promise<{ data: unknown; rest: string }> {
  const dot = spec.indexOf(".");
  const head = dot < 0 ? spec : spec.slice(0, dot);
  const rest = dot < 0 ? "" : spec.slice(dot + 1);
  const [kind, ...args] = head.split(":");
  if (kind === "run") return { data: await api.run(args[0]), rest };
  if (kind === "impact") return { data: await api.impact(args[0], args[1]), rest };
  if (kind === "ablation") return { data: await api.ablation(), rest };
  if (kind === "pareto") {
    const p = await api.pareto();
    return { data: { ...p, n_pareto: p.trials.filter((t) => t.pareto).length }, rest };
  }
  throw new Error(`Unknown template source ${kind}`);
}

function dig(obj: unknown, path: string): unknown {
  return path.split(".").filter(Boolean).reduce<unknown>((o, k) => (o != null && typeof o === "object" ? (o as Record<string, unknown>)[k] : undefined), obj);
}

export function formatValue(v: unknown, fmt: string | undefined): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return "n/a";
  if (fmt === "pct") return `${(v * 100).toFixed(0)}%`;
  if (fmt === "pp") return `${(v * 100).toFixed(1)} percentage points`;
  const d = fmt && /^\d$/.test(fmt) ? Number(fmt) : 1;
  return v.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
}

export async function resolveTemplate(text: string): Promise<string> {
  const jobs: Promise<string>[] = [];
  text.replace(TEMPLATE, (_, spec: string, fmt?: string) => {
    jobs.push(
      source(spec)
        .then(({ data, rest }) => formatValue(dig(data, rest), fmt))
        .catch(() => "n/a"),
    );
    return "";
  });
  const values = await Promise.all(jobs);
  let i = 0;
  return text.replace(TEMPLATE, () => values[i++]);
}
