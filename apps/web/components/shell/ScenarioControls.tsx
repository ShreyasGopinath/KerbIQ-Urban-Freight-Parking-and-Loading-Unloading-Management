"use client";
/**
 * Scenario selector + Run. Choosing a scenario loads its latest completed run
 * (precomputed demo runs first); Run simulates it again with seed 1.
 */
import { ChevronDown, Loader2, Play } from "lucide-react";
import { useScenarios, useRuns, useCreateRun } from "@/lib/api/hooks";
import type { RunRecord } from "@/lib/api/types";
import { useReplay } from "@/lib/replay/ReplayProvider";
import { useUi } from "@/lib/store/ui";

function latestRun(runs: RunRecord[] | undefined, scenario: string): RunRecord | undefined {
  return runs
    ?.filter((r) => r.scenario_name === scenario && r.status === "completed")
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0];
}

export function ScenarioControls() {
  const scenarios = useScenarios();
  const runs = useRuns();
  const create = useCreateRun();
  const { runLoading } = useReplay();
  const scenario = useUi((s) => s.scenario);
  const loadRun = useUi((s) => s.loadRun);
  const selectScenario = useUi((s) => s.selectScenario);

  const onSelect = (name: string) => {
    const r = latestRun(runs.data, name);
    if (r) loadRun(r.run_id, name);
    else {
      selectScenario(name);
      useUi.setState({ runId: null });
    }
  };

  const onRun = () => {
    const name = scenario ?? "baseline";
    create.mutate(name, { onSuccess: (res) => loadRun(res.run_id, name) });
  };

  const busy = create.isPending || runLoading;
  const list = scenarios.data?.scenarios ?? [];
  // A run loaded from elsewhere (Pareto policy, Lab draft) is not a preset:
  // show it as such, and send "Run" to the Policy Lab instead of guessing.
  const isPreset = !!scenario && list.some((s) => s.name === scenario);
  const external = !!scenario && !!scenarios.data && !isPreset;

  return (
    <div className="flex min-w-0 items-center gap-2">
      <label className="relative min-w-0">
        <span className="sr-only">Scenario</span>
        <select
          data-testid="scenario-select"
          value={scenario ?? ""}
          onChange={(e) => onSelect(e.target.value)}
          disabled={scenarios.isPending || scenarios.isError}
          className="h-9 w-36 min-w-0 appearance-none truncate rounded-control border border-line bg-white/[0.04] pr-8 pl-3 text-ui text-ink transition-colors hover:border-line-strong focus-visible:border-flow focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-flow disabled:opacity-60 md:w-56"
        >
          <option value="" disabled>
            {scenarios.isPending ? "Loading scenarios…" : scenarios.isError ? "Scenarios unavailable" : "Choose a scenario"}
          </option>
          {external ? (
            <option value={scenario!} className="bg-ground-2">
              {scenario} (loaded run)
            </option>
          ) : null}
          {list.map((s) => (
            <option key={s.name} value={s.name} className="bg-ground-2">
              {s.name.replaceAll("_", " ")}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute top-1/2 right-2.5 size-4 -translate-y-1/2 text-ink-2" aria-hidden />
      </label>
      <button
        type="button"
        onClick={onRun}
        disabled={busy || !scenario || external}
        data-testid="run-button"
        title={external ? "This run is not a preset: edit and run it in the Policy Lab" : scenario ? `Simulate ${scenario} (seed 1)` : "Choose a scenario first"}
        className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-control bg-flow px-3.5 font-semibold text-[#04201c] transition-[filter,opacity] hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-45"
      >
        {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Play className="size-4" aria-hidden />}
        <span className="sr-only md:not-sr-only">{busy ? "Simulating" : "Run"}</span>
      </button>
      {create.isError ? (
        <span role="alert" className="text-micro text-block-ink">
          Run failed to start
        </span>
      ) : null}
    </div>
  );
}
