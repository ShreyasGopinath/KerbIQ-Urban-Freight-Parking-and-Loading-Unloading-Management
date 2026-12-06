"use client";
/** Preset gallery: the scenarios in scenarios/*.yaml, loadable into the builder. */
import { useState } from "react";
import { api } from "@/lib/api/client";
import { useScenarios } from "@/lib/api/hooks";
import { useLab } from "@/lib/store/lab";
import { ErrorPanel } from "@/components/states/ErrorPanel";
import { cn } from "@/lib/utils";

export function Presets() {
  const sc = useScenarios();
  const load = useLab((s) => s.load);
  const origin = useLab((s) => s.origin);
  const dirty = useLab((s) => s.dirty);
  const [err, setErr] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);

  const doLoad = async (name: string) => {
    setErr(null);
    setConfirm(null);
    try {
      load(await api.scenario(name), name);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };

  if (sc.isError) return <ErrorPanel title="Couldn't load presets" error={sc.error} onRetry={() => void sc.refetch()} />;
  return (
    <section aria-labelledby="presets-h">
      <h2 id="presets-h" className="mb-2 font-semibold text-ink">Presets</h2>
      {err ? <p role="alert" className="mb-2 text-micro text-block-ink">{err}</p> : null}
      <ul className="grid gap-2" data-testid="presets">
        {sc.isPending
          ? Array.from({ length: 4 }, (_, i) => <li key={i} className="skeleton h-20" aria-hidden />)
          : sc.data!.scenarios.map((s) => (
              <li key={s.name}>
                <div className={cn("rounded-[12px] border bg-white/[0.025] p-3 transition-colors", origin === s.name ? "border-flow/60" : "border-line hover:border-line-strong")}>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-medium text-ink">{s.name.replaceAll("_", " ")}</h3>
                    <button
                      type="button"
                      onClick={() => (dirty && origin !== s.name ? setConfirm(s.name) : void doLoad(s.name))}
                      className="shrink-0 rounded-control border border-line-strong px-2.5 py-1 text-micro text-ink hover:bg-white/5"
                      data-testid={`preset-${s.name}`}
                    >
                      Load
                    </button>
                  </div>
                  <p className="mt-1 text-micro text-ink-2">{s.description}</p>
                  <ul className="mt-2 flex flex-wrap gap-1" aria-label="Components">
                    {(s.policies ?? []).map((p) => (
                      <li key={p} className="rounded-full bg-white/[0.06] px-2 py-0.5 text-[10.5px] text-ink-2">{p.replaceAll("_", " ")}</li>
                    ))}
                  </ul>
                  {confirm === s.name ? (
                    <div role="alert" className="mt-2 flex items-center gap-2 rounded-control border border-stress/40 bg-stress/10 p-2 text-micro text-ink">
                      Replace your unsaved edits?
                      <button type="button" onClick={() => void doLoad(s.name)} className="ml-auto underline">Replace</button>
                      <button type="button" onClick={() => setConfirm(null)} className="underline">Keep editing</button>
                    </div>
                  ) : null}
                </div>
              </li>
            ))}
      </ul>
    </section>
  );
}
