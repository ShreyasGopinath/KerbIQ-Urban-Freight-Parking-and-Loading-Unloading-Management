"use client";
/** Run history with scenario cards (seeds, config and scenario hashes). */
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api/client";
import { useRuns } from "@/lib/api/hooks";
import type { RunRecord } from "@/lib/api/types";
import { useUi } from "@/lib/store/ui";
import { cn } from "@/lib/utils";

const STATUS_STYLE: Record<string, string> = {
  completed: "text-ok",
  running: "text-flow",
  queued: "text-ink-2",
  failed: "text-block-ink",
};

function RunCard({ r }: { r: RunRecord }) {
  const loadRun = useUi((s) => s.loadRun);
  const router = useRouter();
  const det = useQuery({ queryKey: ["run", r.run_id], queryFn: () => api.run(r.run_id), staleTime: Infinity, enabled: r.status === "completed" });
  const card = det.data?.scenario_card as Record<string, unknown> | undefined;
  const hash = (k: string) => (typeof card?.[k] === "string" ? (card[k] as string).slice(0, 8) : "…");
  return (
    <li className="rounded-[12px] border border-line bg-white/[0.025] p-3" data-testid="run-card">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="truncate font-medium text-ink">{r.scenario_name.replaceAll("_", " ")}</h3>
        <span className={cn("text-micro", STATUS_STYLE[r.status])}>
          <span aria-hidden className="mr-1 inline-block size-1.5 rounded-full bg-current align-middle" />
          {r.status}
        </span>
      </div>
      <dl className="mt-1.5 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-micro">
        <dt className="text-ink-2">Seeds</dt>
        <dd className="num text-ink">{r.seeds.length === 1 ? r.seeds[0] : `${r.seeds[0]}–${r.seeds[r.seeds.length - 1]} (${r.seeds.length})`}</dd>
        <dt className="text-ink-2">Params hash</dt>
        <dd className="num text-ink" title={String(card?.config_sha256 ?? "")}>{hash("config_sha256")}</dd>
        <dt className="text-ink-2">Scenario hash</dt>
        <dd className="num text-ink" title={String(card?.scenario_sha256 ?? "")}>{card && !card.scenario_sha256 ? "not recorded" : hash("scenario_sha256")}</dd>
        <dt className="text-ink-2">Run</dt>
        <dd className="num truncate text-ink-2">{r.run_id}</dd>
      </dl>
      {r.status === "completed" ? (
        <div className="mt-2 flex gap-2">
          <button type="button" onClick={() => { loadRun(r.run_id, r.scenario_name); router.push("/"); }} className="h-7 flex-1 rounded-control border border-line-strong text-micro text-ink hover:bg-white/5">Replay</button>
          <button type="button" onClick={() => router.push(`/compare?a=demo_batch_baseline&b=${encodeURIComponent(r.run_id)}`)} className="h-7 flex-1 rounded-control border border-line-strong text-micro text-ink hover:bg-white/5">Compare</button>
        </div>
      ) : r.error ? (
        <p className="mt-1.5 text-micro text-block-ink">{r.error}</p>
      ) : null}
    </li>
  );
}

export function RunHistory() {
  const runs = useRuns();
  const [showDemo, setShowDemo] = useState(false);
  const list = (runs.data ?? []).filter((r) => showDemo || !r.run_id.startsWith("demo_"));
  return (
    <section aria-labelledby="hist-h" data-testid="run-history">
      <div className="mb-2 flex items-center justify-between">
        <h2 id="hist-h" className="font-semibold text-ink">Run history</h2>
        <label className="flex items-center gap-1.5 text-micro text-ink-2">
          <input type="checkbox" checked={showDemo} onChange={(e) => setShowDemo(e.target.checked)} className="accent-flow" />
          Show demo runs
        </label>
      </div>
      {runs.isPending ? <div className="skeleton h-24" role="status" aria-label="Loading runs" /> : null}
      {runs.data && list.length === 0 ? <p className="text-ink-2">No runs yet. Load a preset, adjust it and press Run.</p> : null}
      <ul className="grid gap-2">
        {list.slice(0, 30).map((r) => (
          <RunCard key={r.run_id} r={r} />
        ))}
      </ul>
    </section>
  );
}
