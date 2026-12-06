"use client";
/** Selected trial: objectives, parameters and the two hand-offs (replay, Policy Lab). */
import { Loader2, Play, SlidersHorizontal } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api/client";
import type { ParetoTrial, ScenarioDoc } from "@/lib/api/types";
import { DIMS } from "@/lib/pareto/model";
import { useLab } from "@/lib/store/lab";
import { useUi } from "@/lib/store/ui";

const fmt = (n: number, unit: string) =>
  unit === "₹" ? `₹${Math.round(n).toLocaleString("en-IN")}` : unit === "%" ? `${n.toFixed(1)}%` : `${n.toFixed(unit === "Gini" ? 3 : 2)} ${unit}`;

export function TrialPanel({ trial }: { trial: ParetoTrial | null }) {
  const router = useRouter();
  const loadRun = useUi((s) => s.loadRun);
  const loadDraft = useLab((s) => s.load);
  const [opening, setOpening] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  if (!trial) {
    return (
      <div className="p-4 text-ink-2" data-testid="trial-panel-empty">
        <p className="font-medium text-ink">Pick a policy</p>
        <p className="mt-1 text-micro">Click a point or a line to see its settings, replay it, or open it in the Policy Lab. Drag on the chart or along an axis to narrow the set.</p>
      </div>
    );
  }

  const replay = () => {
    if (!trial.replay_run_id) return;
    loadRun(trial.replay_run_id, `Pareto trial ${trial.trial}`);
    router.push("/");
  };
  const openInLab = async () => {
    setErr(null);
    setOpening(true);
    try {
      const v = await api.validateScenario({ yaml_text: trial.scenario_yaml });
      if (!v.valid || !v.scenario) throw new Error((v.errors ?? []).join(" ") || "This trial's scenario did not validate");
      loadDraft({ ...(v.scenario as ScenarioDoc), name: `pareto_trial_${trial.trial}` }, `Pareto trial ${trial.trial}`);
      router.push("/lab");
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      setOpening(false);
    }
  };

  return (
    <div className="p-4" data-testid="trial-panel">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold text-ink">Trial {trial.trial}</h2>
        <span className="text-micro text-ink-2">
          {trial.pareto ? "Pareto-optimal" : "Dominated"}
          {trial.feasible ? "" : ", over budget"}
        </span>
      </div>
      <div className="mt-3 grid gap-2">
        <button
          type="button"
          onClick={replay}
          disabled={!trial.replay_run_id}
          data-testid="replay-policy"
          className="inline-flex h-10 items-center justify-center gap-2 rounded-control bg-flow font-semibold text-[#04201c] hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-45"
        >
          <Play className="size-4" /> Replay this policy
        </button>
        {!trial.replay_run_id ? <p className="text-micro text-ink-2">{trial.pareto ? "No precomputed replay. Run `make demo-full`, or open it in the Policy Lab and run it." : "Replays are precomputed for Pareto-optimal policies. Open it in the Policy Lab to run it."}</p> : null}
        <button type="button" onClick={() => void openInLab()} disabled={opening} data-testid="open-in-lab" className="inline-flex h-9 items-center justify-center gap-2 rounded-control border border-line-strong text-ink hover:bg-white/5 disabled:opacity-50">
          {opening ? <Loader2 className="size-4 animate-spin" /> : <SlidersHorizontal className="size-4" />} Open in Policy Lab
        </button>
        {err ? <p role="alert" className="text-micro text-block-ink">{err}</p> : null}
      </div>
      <h3 className="mt-4 mb-1 text-micro text-ink-2">Outcomes, mean over the study seeds</h3>
      <dl className="num grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5 text-micro">
        {DIMS.map((d) => (
          <div key={d.key} className="contents">
            <dt className="text-ink-2">{d.label}</dt>
            <dd className="text-right text-ink">{fmt(d.get(trial), d.unit)}</dd>
          </div>
        ))}
        <dt className="text-ink-2">Kerb revenue</dt>
        <dd className="text-right text-ink">{trial.revenue_inr == null ? "not recorded" : fmt(trial.revenue_inr, "₹")}</dd>
      </dl>
      <h3 className="mt-4 mb-1 text-micro text-ink-2">Policy settings</h3>
      <dl className="num grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5 text-micro">
        {Object.entries(trial.params).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-ink-2">{k.replaceAll("_", " ")}</dt>
            <dd className="text-right text-ink">{typeof v === "number" ? (Number.isInteger(v) ? v : v.toFixed(2)) : String(v)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
