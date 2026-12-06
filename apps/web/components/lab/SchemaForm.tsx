"use client";
/**
 * Form controls generated from a JSON schema (Pydantic models via the API).
 * Bounded numbers get a slider + number input; times of day (`*_s`, max
 * 86 400) get an HH:MM slider; enums a select; booleans a switch; vehicle
 * class lists checkboxes; arrays of objects repeatable sub-forms. Validation
 * messages appear inline under the field they belong to.
 */
import { Plus, X } from "lucide-react";
import { useId } from "react";
import { defaultFor, resolve, unwrapNullable, type Defs, type JsonSchema } from "@/lib/schema/zodFromJsonSchema";
import { clock } from "@/lib/time";
import { cn } from "@/lib/utils";

const VEHICLE_CLASSES = ["handcart", "cargobike", "goods3w", "lcv", "mcv"] as const;

export type Errors = Record<string, string>;

const human = (s: string) =>
  s
    .replace(/_/g, " ")
    .replace(/\b(inr|s|kmh|m)\b$/i, (u) => ({ inr: "(INR)", s: "", kmh: "(km/h)", m: "(m)" })[u.toLowerCase()] ?? u)
    .replace(/^\w/, (c) => c.toUpperCase())
    .trim();

function Message({ errors, path }: { errors: Errors; path: string }) {
  const m = errors[path];
  return m ? (
    <p role="alert" className="mt-1 text-micro text-block-ink" data-testid={`error-${path}`}>
      {m}
    </p>
  ) : null;
}

interface FieldProps {
  name: string;
  schema: JsonSchema;
  defs: Defs;
  value: unknown;
  onChange: (v: unknown) => void;
  path: string;
  errors: Errors;
}

function NumberField({ name, schema, value, onChange, path, errors }: FieldProps) {
  const id = useId();
  const isInt = schema.type === "integer";
  const lo = schema.minimum ?? schema.exclusiveMinimum;
  const hi = schema.maximum ?? schema.exclusiveMaximum;
  const timeOfDay = name.endsWith("_s") && hi === 86400;
  const bounded = lo !== undefined && hi !== undefined;
  const step = timeOfDay ? 300 : isInt ? 1 : bounded && hi! - lo! <= 1 ? 0.01 : bounded ? (hi! - lo!) / 200 : "any";
  const num = typeof value === "number" ? value : Number(value ?? 0);
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-ink-2">
          {human(name)}
        </label>
        {timeOfDay ? <span className="num text-ink">{clock(num)}</span> : null}
      </div>
      <div className="mt-1 flex items-center gap-2">
        {bounded ? (
          <input
            type="range"
            aria-label={`${human(name)} slider`}
            min={lo}
            max={hi}
            step={step}
            value={Number.isFinite(num) ? num : 0}
            onChange={(e) => onChange(Number(e.target.value))}
            className="h-1.5 min-w-0 flex-1 cursor-pointer accent-flow"
          />
        ) : null}
        <input
          id={id}
          type="number"
          inputMode="decimal"
          step={step}
          value={Number.isFinite(num) ? num : ""}
          onChange={(e) => onChange(e.target.value === "" ? NaN : Number(e.target.value))}
          aria-invalid={!!errors[path]}
          data-testid={`field-${path}`}
          className={cn(
            "num h-8 rounded-control border bg-white/[0.04] px-2 text-ui text-ink focus-visible:border-flow focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-flow",
            bounded ? "w-24" : "w-full",
            errors[path] ? "border-block" : "border-line",
          )}
        />
      </div>
      <Message errors={errors} path={path} />
    </div>
  );
}

function ClassesField({ name, value, onChange, path, errors }: FieldProps) {
  const sel = new Set(Array.isArray(value) ? (value as string[]) : []);
  return (
    <fieldset>
      <legend className="text-ink-2">{human(name)}</legend>
      <div className="mt-1 flex flex-wrap gap-1.5">
        {VEHICLE_CLASSES.map((c) => (
          <label key={c} className={cn("flex cursor-pointer items-center gap-1.5 rounded-full border px-2 py-0.5 text-micro", sel.has(c) ? "border-flow/60 bg-flow/15 text-ink" : "border-line text-ink-2")}>
            <input
              type="checkbox"
              className="sr-only"
              checked={sel.has(c)}
              onChange={() => {
                const next = new Set(sel);
                if (next.has(c)) next.delete(c);
                else next.add(c);
                onChange(VEHICLE_CLASSES.filter((x) => next.has(x)));
              }}
            />
            {c}
          </label>
        ))}
      </div>
      <Message errors={errors} path={path} />
    </fieldset>
  );
}

export function Field(props: FieldProps) {
  const { name, schema: raw, defs, value, onChange, path, errors } = props;
  const { schema, nullable } = unwrapNullable(raw, defs);
  const id = useId();
  const t = Array.isArray(schema.type) ? schema.type[0] : schema.type;

  if (nullable && (value === null || value === undefined)) {
    return (
      <div className="flex items-center justify-between gap-2">
        <span className="text-ink-2">{human(name)}</span>
        <button type="button" onClick={() => onChange(defaultFor({ ...schema, default: undefined }, defs))} className="text-micro text-flow hover:underline">
          Set (uses model default now)
        </button>
      </div>
    );
  }
  const clear = nullable ? (
    <button type="button" onClick={() => onChange(null)} className="text-micro text-ink-2 hover:text-ink">
      Use default
    </button>
  ) : null;

  if (schema.enum) {
    return (
      <div>
        <label htmlFor={id} className="text-ink-2">{human(name)}</label>
        <select id={id} value={String(value ?? "")} onChange={(e) => onChange(schema.enum!.every((o) => typeof o === "number") ? Number(e.target.value) : e.target.value)} data-testid={`field-${path}`} className="mt-1 h-8 w-full rounded-control border border-line bg-white/[0.04] px-2 text-ui text-ink">
          {schema.enum.map((o) => (
            <option key={String(o)} value={String(o)} className="bg-ground-2">{name === "legal_flag" ? (o === 1 ? "Loading bay" : "No-stopping kerb") : human(String(o))}</option>
          ))}
        </select>
        <Message errors={errors} path={path} />
      </div>
    );
  }
  if (t === "number" || t === "integer") return <div>{clear}<NumberField {...props} schema={schema} /></div>;
  if (t === "boolean") {
    return (
      <label className="flex cursor-pointer items-center justify-between gap-3">
        <span className="text-ink-2">{human(name)}</span>
        <input type="checkbox" role="switch" checked={!!value} onChange={(e) => onChange(e.target.checked)} className="size-4 accent-flow" data-testid={`field-${path}`} />
      </label>
    );
  }
  if (t === "string") {
    return (
      <div>
        <label htmlFor={id} className="text-ink-2">{human(name)}</label>
        <input id={id} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} data-testid={`field-${path}`} className="mt-1 h-8 w-full rounded-control border border-line bg-white/[0.04] px-2 text-ui text-ink" />
        <Message errors={errors} path={path} />
      </div>
    );
  }
  if (t === "array" && name.endsWith("classes")) return <ClassesField {...props} schema={schema} />;
  if (t === "array" && schema.items && resolve(schema.items, defs).properties) {
    const item = resolve(schema.items, defs);
    const list = Array.isArray(value) ? (value as unknown[]) : [];
    return (
      <fieldset className="rounded-[10px] border border-line p-2.5">
        <legend className="px-1 text-ink-2">{human(name)}</legend>
        <ol className="space-y-2">
          {list.map((it, i) => (
            <li key={i} className="relative rounded-[8px] bg-white/[0.03] p-2 pr-8">
              <button type="button" aria-label={`Remove ${human(name)} ${i + 1}`} onClick={() => onChange(list.filter((_, j) => j !== i))} className="absolute top-1.5 right-1.5 grid size-6 place-items-center rounded text-ink-2 hover:text-ink">
                <X className="size-3.5" />
              </button>
              <ObjectFields schema={item} defs={defs} value={it as Record<string, unknown>} onChange={(v) => onChange(list.map((x, j) => (j === i ? v : x)))} path={`${path}.${i}`} errors={errors} />
            </li>
          ))}
        </ol>
        <button type="button" onClick={() => onChange([...list, defaultFor(item, defs)])} className="mt-2 inline-flex items-center gap-1 text-micro text-flow hover:underline">
          <Plus className="size-3.5" /> Add {human(name).replace(/s$/, "").toLowerCase()}
        </button>
        <Message errors={errors} path={path} />
      </fieldset>
    );
  }
  if (t === "object" && schema.properties) {
    return (
      <fieldset className="rounded-[10px] border border-line p-2.5">
        <legend className="px-1 text-ink-2">{human(name)}</legend>
        {clear}
        <ObjectFields schema={schema} defs={defs} value={(value ?? {}) as Record<string, unknown>} onChange={onChange} path={path} errors={errors} />
      </fieldset>
    );
  }
  // Advanced structures (e.g. explicit patrol routes) are not edited here; they keep their loaded values.
  return (
    <p className="text-micro text-ink-2">
      {human(name)}: kept as loaded <span className="num">({Array.isArray(value) ? `${value.length} items` : value === null ? "default" : "set"})</span>
    </p>
  );
}

export function ObjectFields({
  schema,
  defs,
  value,
  onChange,
  path,
  errors,
  skip = [],
}: {
  schema: JsonSchema;
  defs: Defs;
  value: Record<string, unknown>;
  onChange: (v: Record<string, unknown>) => void;
  path: string;
  errors: Errors;
  skip?: string[];
}) {
  const props = resolve(schema, defs).properties ?? {};
  return (
    <div className="space-y-3">
      {Object.entries(props)
        .filter(([k]) => !skip.includes(k))
        .map(([k, s]) => (
          <Field
            key={k}
            name={k}
            schema={s}
            defs={defs}
            value={value?.[k]}
            onChange={(v) => onChange({ ...value, [k]: v })}
            path={path ? `${path}.${k}` : k}
            errors={errors}
          />
        ))}
    </div>
  );
}
