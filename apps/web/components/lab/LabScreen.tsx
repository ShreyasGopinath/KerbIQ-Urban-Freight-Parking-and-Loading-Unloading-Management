"use client";
/** Policy Lab: presets, schema-driven builder, run + history. */
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { TopBar } from "@/components/shell/TopBar";
import { useLab } from "@/lib/store/lab";
import { Builder, EMPTY_DRAFT } from "./Builder";
import { Presets } from "./Presets";
import { RunHistory } from "./RunHistory";
import { RunPanel } from "./RunPanel";
import { useScenarioValidation } from "./useScenarioValidation";

export function LabScreen() {
  const draft = useLab((s) => s.draft);
  const origin = useLab((s) => s.origin);
  const dirty = useLab((s) => s.dirty);
  const pending = useLab((s) => s.pendingHref);
  const hold = useLab((s) => s.hold);
  const router = useRouter();
  const v = useScenarioValidation(draft ?? EMPTY_DRAFT);

  // Browser-level guard (reload/close) while edits are unsaved.
  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [dirty]);

  return (
    <main id="main" tabIndex={-1} className="relative h-dvh overflow-y-auto bg-ground bg-[radial-gradient(80%_60%_at_70%_0%,rgb(45_212_191_/_0.06),transparent)]" data-testid="lab">
      <TopBar />
      <div className="mx-auto max-w-[1440px] px-gutter pt-[calc(var(--spacing-topbar)+var(--spacing-gutter)*2.5)] pb-10">
        {pending ? (
          <div role="alert" className="mb-3 flex flex-wrap items-center gap-3 rounded-[12px] border border-stress/50 bg-stress/10 px-4 py-2.5 text-ink" data-testid="unsaved-banner">
            You have unsaved changes to this scenario.
            <button type="button" className="ml-auto rounded-control border border-line-strong px-3 py-1" onClick={() => hold(null)}>Stay and keep editing</button>
            <button type="button" className="rounded-control bg-stress px-3 py-1 font-medium text-[#2a1a00]" onClick={() => { const to = pending; useLab.setState({ dirty: false, pendingHref: null }); router.push(to); }}>
              Leave without running
            </button>
          </div>
        ) : null}
        <header className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
          <h1 className="text-lg font-semibold tracking-tight text-ink">Policy Lab</h1>
          <p className="text-micro text-ink-2">
            {origin ? <>Editing <span className="text-ink">{origin}</span>{dirty ? " (unsaved changes)" : ""}</> : "Start from a preset or build from scratch."}
          </p>
        </header>
        <div className="grid gap-4 lg:grid-cols-[18rem_minmax(0,1fr)_20rem]">
          <div className="glass max-h-none p-4 lg:max-h-[calc(100dvh-9rem)] lg:overflow-y-auto"><Presets /></div>
          <div className="glass p-4" data-testid="builder">
            <Builder errors={v.fieldErrors} serverErrors={v.serverErrors} checking={v.checking} />
          </div>
          <div className="space-y-4">
            <RunPanel valid={v.valid} />
            <div className="glass p-4 lg:max-h-[calc(100dvh-26rem)] lg:overflow-y-auto"><RunHistory /></div>
          </div>
        </div>
      </div>
    </main>
  );
}
