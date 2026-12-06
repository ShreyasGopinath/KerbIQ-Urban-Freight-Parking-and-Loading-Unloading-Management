"use client";
/**
 * One Copilot message: tool steps, proposed-scenario cards (Run / Open in Lab),
 * run progress, the verified answer with footnoted sources, and the labels
 * that matter for trust (recorded replay, automatic summary, refusal).
 */
import { AlertTriangle, CheckCircle2, Loader2, Play, SlidersHorizontal, XCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Markdown } from "@/components/report/Markdown";
import { api } from "@/lib/api/client";
import type { ScenarioDoc } from "@/lib/api/types";
import { useCopilot, type Msg, type Proposal, type RunRef } from "@/lib/copilot/store";
import { TOOL_LABEL } from "@/lib/copilot/types";
import { useLab } from "@/lib/store/lab";
import { useUi } from "@/lib/store/ui";

function ProposalCard({ p, live }: { p: Proposal; live: boolean }) {
  const router = useRouter();
  const seeds = useCopilot((s) => s.status?.run_seeds ?? null);
  const [state, setState] = useState<"idle" | "busy" | "error">("idle");
  const [err, setErr] = useState("");
  const name = String(p.scenario.name ?? "copilot scenario");
  const run = async () => {
    setState("busy");
    try {
      const r = await api.createRunFromScenario(p.scenario as unknown as ScenarioDoc, Array.from({ length: seeds ?? 1 }, (_, i) => i + 1));
      useUi.getState().loadRun(r.run_id, name);
      useCopilot.getState().setOpen(false);
      router.push("/");
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      setState("error");
    }
  };
  return (
    <div className="rounded-[12px] border border-line-strong bg-white/[0.03] p-3" data-testid="copilot-proposal">
      <p className="text-micro text-ink-2">Proposed scenario (validated)</p>
      <p className="font-medium text-ink">{name.replaceAll("_", " ")}</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-micro text-ink-2">
        {p.summary.slice(0, 6).map((s, i) => <li key={i}>{s}</li>)}
      </ul>
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" disabled={!live || !seeds || state === "busy"} onClick={() => void run()} className="inline-flex h-8 items-center gap-1.5 rounded-control bg-flow px-3 font-semibold text-[#04201c] hover:brightness-110 disabled:opacity-45" data-testid="copilot-run">
          {state === "busy" ? <Loader2 className="size-3.5 animate-spin" /> : <Play className="size-3.5" />} {seeds ? `Run ${seeds} seed${seeds === 1 ? "" : "s"}` : "Run"}
        </button>
        <button type="button" onClick={() => { useLab.getState().load(p.scenario as unknown as ScenarioDoc, `Copilot: ${name}`); useCopilot.getState().setOpen(false); router.push("/lab"); }} className="inline-flex h-8 items-center gap-1.5 rounded-control border border-line-strong px-3 text-ink hover:bg-white/5">
          <SlidersHorizontal className="size-3.5" /> Open in Lab
        </button>
      </div>
      {!live ? <p className="mt-1 text-[10.5px] text-ink-2">Running needs the live API.</p> : null}
      {state === "error" ? <p role="alert" className="mt-1 text-micro text-block-ink">{err}</p> : null}
    </div>
  );
}

function RunLine({ r }: { r: RunRef }) {
  const router = useRouter();
  if (r.status === "running") {
    return <p className="flex items-center gap-1.5 text-micro text-ink-2"><Loader2 className="size-3.5 animate-spin" aria-hidden /> Simulating {r.seeds ?? ""} seeds ({r.run_id})…</p>;
  }
  if (r.status === "failed") return <p className="text-micro text-block-ink">Run {r.run_id} failed.</p>;
  return (
    <p className="flex items-center gap-1.5 text-micro text-ink-2">
      <CheckCircle2 className="size-3.5 text-ok" aria-hidden /> Run {r.run_id} complete.
      <button type="button" className="underline hover:text-ink" onClick={() => { useUi.getState().loadRun(r.run_id, r.run_id); useCopilot.getState().setOpen(false); router.push("/"); }}>Replay it</button>
    </p>
  );
}

export function CopilotMessage({ m, live }: { m: Msg; live: boolean }) {
  if (m.role === "user") {
    return (
      <div className="ml-8 rounded-[12px] bg-flow/15 px-3 py-2 text-ink" data-testid="copilot-user">
        {m.recorded ? <span className="sr-only">Recorded question: </span> : null}
        {m.text}
      </div>
    );
  }
  return (
    <div className="space-y-2" data-testid="copilot-answer" data-kind={m.kind ?? "pending"}>
      {m.recorded ? (
        <p className="inline-flex items-center gap-1 rounded-full border border-stress/50 px-2 py-0.5 text-[10.5px] font-medium text-stress" data-testid="copilot-recorded-label">
          Recorded response, not live ({m.recorded.model}, {new Date(m.recorded.recorded_at).toLocaleDateString("en-IN")})
        </p>
      ) : null}
      {m.steps?.length ? (
        <ul className="space-y-0.5" aria-label="Copilot steps">
          {m.steps.map((s, i) => (
            <li key={i} className="flex items-center gap-1.5 text-micro text-ink-2">
              {s.status === "started" ? <Loader2 className="size-3.5 animate-spin" aria-hidden /> : s.status === "done" ? <CheckCircle2 className="size-3.5 text-ok" aria-hidden /> : <XCircle className="size-3.5 text-stress" aria-hidden />}
              {TOOL_LABEL[s.name] ?? s.name}{s.status === "error" ? " (needs a fix)" : ""}
            </li>
          ))}
        </ul>
      ) : null}
      {m.proposals?.map((p) => <ProposalCard key={p.proposal_id} p={p} live={live && !m.recorded} />)}
      {m.runs?.map((r) => <RunLine key={r.run_id} r={r} />)}
      {m.pending ? (
        <p className="flex items-center gap-1.5 text-ink-2" role="status"><Loader2 className="size-4 animate-spin" aria-hidden /> {m.statusText ?? "Working…"}</p>
      ) : null}
      {m.error ? (
        <p role="alert" className="flex items-start gap-1.5 rounded-[10px] border border-block/40 px-2.5 py-2 text-micro text-block-ink"><AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />{m.error}</p>
      ) : null}
      {m.text ? (
        <div className={`copilot-md space-y-2 text-ui text-ink [&_h2]:mt-2 [&_h2]:text-[13px] [&_h2]:font-semibold ${m.kind === "refusal" || m.kind === "blocked" ? "rounded-[10px] border border-stress/40 p-2.5" : ""}`}>
          <Markdown source={m.text} skipTitle={false} />
        </div>
      ) : null}
      {m.kind === "fallback" ? (
        <p className="text-[10.5px] text-stress" data-testid="copilot-fallback">Automatic summary: the model&apos;s wording couldn&apos;t be verified{m.reason ? ` (${m.reason})` : ""}, so these figures are templated from the results.</p>
      ) : null}
      {m.footnotes?.length ? (
        <details className="text-[10.5px] text-ink-2" data-testid="copilot-sources">
          <summary className="cursor-pointer hover:text-ink">Sources: every number checked against tool results ({m.footnotes.length})</summary>
          <ol className="num mt-1 space-y-0.5">
            {m.footnotes.map((f) => <li key={f.id}>[{f.id}] {f.source.replace(/^\d+:/, "")}</li>)}
          </ol>
        </details>
      ) : null}
    </div>
  );
}
