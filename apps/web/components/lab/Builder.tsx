"use client";
/**
 * Scenario builder: name, description, a list of policy components (each with
 * controls generated from that policy's schema) and optional enforcement.
 */
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import type { ScenarioDoc } from "@/lib/api/types";
import { defaultFor, type Defs } from "@/lib/schema/zodFromJsonSchema";
import { useLab } from "@/lib/store/lab";
import { ObjectFields, type Errors } from "./SchemaForm";
import { useSchemas } from "./useScenarioValidation";

const POLICY_LABEL: Record<string, string> = {
  static_zones: "Static loading zones",
  flex_zones: "Flex zones (time of day)",
  reservation: "Bay reservation",
  dynamic_pricing: "Dynamic kerb pricing",
  offpeak: "Off-peak incentive",
  micro_hub: "Micro-hub + cargo bikes",
};

export const EMPTY_DRAFT: ScenarioDoc = { name: "my_policy", description: "", policy: "baseline", policies: [], enforcement: null, params_override: {} };

export function Builder({ errors, serverErrors, checking }: { errors: Errors; serverErrors: string[]; checking: boolean }) {
  const schemas = useSchemas();
  const draft = useLab((s) => s.draft) ?? EMPTY_DRAFT;
  const edit = useLab((s) => s.edit);
  const [adding, setAdding] = useState("");
  if (!schemas) return <div className="skeleton h-64 w-full" role="status" aria-label="Loading scenario schema" />;

  const set = (patch: Partial<ScenarioDoc>) => edit({ ...draft, ...patch });
  const free = schemas.types.filter((t) => !draft.policies.some((p) => p.type === t));

  return (
    <form className="space-y-4" onSubmit={(e) => e.preventDefault()} aria-label="Scenario builder" noValidate>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="text-ink-2">Name</span>
          <input
            value={draft.name}
            onChange={(e) => set({ name: e.target.value })}
            aria-invalid={!!errors["name"]}
            data-testid="field-name"
            className="mt-1 h-9 w-full rounded-control border border-line bg-white/[0.04] px-2.5 text-ink"
          />
          {errors["name"] ? <span role="alert" className="mt-1 block text-micro text-block-ink" data-testid="error-name">{errors["name"]}</span> : null}
        </label>
        <label className="block">
          <span className="text-ink-2">Description</span>
          <input value={draft.description ?? ""} onChange={(e) => set({ description: e.target.value })} className="mt-1 h-9 w-full rounded-control border border-line bg-white/[0.04] px-2.5 text-ink" />
        </label>
      </div>

      <section aria-labelledby="pol-h" className="space-y-3">
        <h3 id="pol-h" className="font-semibold text-ink">Policy components</h3>
        {draft.policies.length === 0 ? <p className="text-ink-2">No components: this is the baseline (free kerb, sparse enforcement).</p> : null}
        {draft.policies.map((p, i) => {
          const s = schemas.policies[p.type];
          return (
            <section key={`${p.type}-${i}`} className="rounded-[12px] border border-line bg-white/[0.025] p-3" data-testid={`policy-${p.type}`}>
              <header className="mb-2.5 flex items-center justify-between gap-2">
                <h4 className="font-medium text-ink">{POLICY_LABEL[p.type] ?? p.type}</h4>
                <button type="button" aria-label={`Remove ${POLICY_LABEL[p.type] ?? p.type}`} onClick={() => set({ policies: draft.policies.filter((_, j) => j !== i) })} className="grid size-7 place-items-center rounded-control text-ink-2 hover:text-block-ink">
                  <Trash2 className="size-4" />
                </button>
              </header>
              {errors[`policies.${i}`] ? <p role="alert" className="mb-2 text-micro text-block-ink">{errors[`policies.${i}`]}</p> : null}
              {s ? (
                <ObjectFields
                  schema={s}
                  defs={(s.$defs ?? {}) as Defs}
                  value={p.params}
                  onChange={(params) => set({ policies: draft.policies.map((x, j) => (j === i ? { ...x, params } : x)) })}
                  path={`policies.${i}.params`}
                  errors={errors}
                />
              ) : null}
            </section>
          );
        })}
        {free.length ? (
          <div className="flex items-center gap-2">
            <label className="sr-only" htmlFor="add-policy">Add a policy component</label>
            <select id="add-policy" value={adding} onChange={(e) => setAdding(e.target.value)} data-testid="add-policy" className="h-9 min-w-0 flex-1 rounded-control border border-line bg-white/[0.04] px-2 text-ink">
              <option value="" className="bg-ground-2">Add a policy component…</option>
              {free.map((t) => (
                <option key={t} value={t} className="bg-ground-2">{POLICY_LABEL[t] ?? t}</option>
              ))}
            </select>
            <button
              type="button"
              disabled={!adding}
              onClick={() => {
                const s = schemas.policies[adding];
                set({ policies: [...draft.policies, { type: adding, params: (defaultFor(s, (s.$defs ?? {}) as Defs) as Record<string, unknown>) ?? {} }] });
                setAdding("");
              }}
              className="inline-flex h-9 items-center gap-1 rounded-control border border-line-strong px-3 text-ink disabled:opacity-40"
            >
              <Plus className="size-4" /> Add
            </button>
          </div>
        ) : null}
      </section>

      <section aria-labelledby="enf-h" className="rounded-[12px] border border-line bg-white/[0.025] p-3">
        <header className="mb-2 flex items-center justify-between">
          <h3 id="enf-h" className="font-medium text-ink">Enforcement</h3>
          <label className="flex items-center gap-2 text-micro text-ink-2">
            <input
              type="checkbox"
              checked={draft.enforcement != null}
              onChange={(e) => set({ enforcement: e.target.checked ? (defaultFor(schemas.enforcement, schemas.defs) as Record<string, unknown>) : null })}
              className="accent-flow"
              data-testid="toggle-enforcement"
            />
            Override city defaults
          </label>
        </header>
        {draft.enforcement ? (
          <ObjectFields schema={schemas.enforcement} defs={schemas.defs} value={draft.enforcement} onChange={(v) => set({ enforcement: v })} path="enforcement" errors={errors} skip={["patrol_units", "fine_prob_by_hour"]} />
        ) : (
          <p className="text-micro text-ink-2">Uses the calibrated city enforcement (fine rate and amount from params).</p>
        )}
      </section>

      {draft.bay_overrides?.length && schemas.bayOverride ? (
        <section aria-labelledby="bays-h" className="rounded-[12px] border border-line bg-white/[0.025] p-3" data-testid="bay-overrides">
          <h3 id="bays-h" className="mb-2 font-medium text-ink">Individual bay changes</h3>
          <ul className="space-y-2">
            {draft.bay_overrides.map((o, i) => (
              <li key={o.bay_id} className="rounded-[8px] bg-white/[0.03] p-2">
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <span className="num truncate text-micro text-ink" title={o.bay_id}>{o.bay_id}</span>
                  <button type="button" aria-label={`Remove change to bay ${o.bay_id}`} onClick={() => set({ bay_overrides: draft.bay_overrides!.filter((_, j) => j !== i) })} className="grid size-7 place-items-center rounded-control text-ink-2 hover:text-block-ink">
                    <Trash2 className="size-4" />
                  </button>
                </div>
                <ObjectFields
                  schema={schemas.bayOverride}
                  defs={schemas.defs}
                  value={o as unknown as Record<string, unknown>}
                  onChange={(v) => set({ bay_overrides: draft.bay_overrides!.map((x, j) => (j === i ? (v as typeof x) : x)) })}
                  path={`bay_overrides.${i}`}
                  errors={errors}
                  skip={["bay_id"]}
                />
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div aria-live="polite" className="min-h-5 text-micro">
        {checking ? <span className="text-ink-2">Checking with the simulator…</span> : null}
        {serverErrors.map((m, i) => (
          <p key={i} role="alert" className="text-block-ink" data-testid="server-error">{m}</p>
        ))}
      </div>
    </form>
  );
}
