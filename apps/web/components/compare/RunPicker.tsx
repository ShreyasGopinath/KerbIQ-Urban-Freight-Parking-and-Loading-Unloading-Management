"use client";
/** Select a completed run, grouped by origin (demo batches, demo replays, Pareto, yours). */
import { useRuns } from "@/lib/api/hooks";
import type { RunRecord } from "@/lib/api/types";

const group = (r: RunRecord) =>
  r.run_id.startsWith("demo_batch_")
    ? "Demo scenarios, 20 seeds"
    : r.run_id.startsWith("demo_pareto_")
      ? "Pareto policies, 1 seed"
      : r.run_id.startsWith("demo_")
        ? "Demo scenarios, 1 seed"
        : "Your runs";

export function runLabel(r: RunRecord) {
  const n = r.seeds.length;
  return `${r.scenario_name.replaceAll("_", " ")} (${n} seed${n === 1 ? "" : "s"})`;
}

export function RunPicker({ label, value, onChange, testId }: { label: string; value: string | null; onChange: (id: string) => void; testId: string }) {
  const runs = useRuns();
  const done = (runs.data ?? []).filter((r) => r.status === "completed");
  const groups = ["Demo scenarios, 20 seeds", "Demo scenarios, 1 seed", "Your runs", "Pareto policies, 1 seed"];
  return (
    <label className="flex min-w-0 items-center gap-2">
      <span className="shrink-0 text-micro text-ink-2">{label}</span>
      <select
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        data-testid={testId}
        disabled={runs.isPending}
        className="h-9 min-w-0 flex-1 rounded-control border border-line bg-white/[0.04] px-2 text-ui text-ink"
      >
        {value && !done.some((r) => r.run_id === value) ? <option value={value}>{value}</option> : null}
        {groups.map((g) => {
          const items = done.filter((r) => group(r) === g);
          return items.length ? (
            <optgroup key={g} label={g} className="bg-ground-2">
              {items.map((r) => (
                <option key={r.run_id} value={r.run_id} className="bg-ground-2">
                  {runLabel(r)}
                </option>
              ))}
            </optgroup>
          ) : null;
        })}
      </select>
    </label>
  );
}
