/**
 * Convert the subset of JSON Schema that Pydantic emits for KerbIQ scenarios
 * into zod validators, so the builder validates inline as the user edits.
 * The API (/scenarios/validate, POST /runs) remains the authority.
 *
 * Supported: number/integer (minimum, maximum, exclusive*), boolean, string
 * (enum, const), array (items, prefixItems, minItems, maxItems), object
 * (properties, required, additionalProperties), anyOf (incl. null), $ref into
 * $defs. Anything else validates as unknown.
 */
import { z } from "zod";

export interface JsonSchema {
  type?: string | string[];
  properties?: Record<string, JsonSchema>;
  required?: string[];
  items?: JsonSchema;
  prefixItems?: JsonSchema[];
  minItems?: number;
  maxItems?: number;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  exclusiveMaximum?: number;
  enum?: unknown[];
  const?: unknown;
  anyOf?: JsonSchema[];
  $ref?: string;
  $defs?: Record<string, JsonSchema>;
  default?: unknown;
  title?: string;
  description?: string;
  additionalProperties?: boolean | JsonSchema;
}

export type Defs = Record<string, JsonSchema>;

export function resolve(s: JsonSchema, defs: Defs): JsonSchema {
  if (s.$ref) {
    const name = s.$ref.replace("#/$defs/", "");
    return defs[name] ?? {};
  }
  return s;
}

/** The non-null branch of `anyOf: [X, {type: null}]`, and whether null is allowed. */
export function unwrapNullable(s: JsonSchema, defs: Defs): { schema: JsonSchema; nullable: boolean } {
  if (!s.anyOf) return { schema: resolve(s, defs), nullable: false };
  const nonNull = s.anyOf.filter((x) => x.type !== "null");
  const nullable = nonNull.length !== s.anyOf.length;
  return { schema: nonNull.length === 1 ? resolve(nonNull[0], defs) : s, nullable };
}

export function zodFromJsonSchema(input: JsonSchema, defs: Defs = input.$defs ?? {}): z.ZodType {
  const s = resolve(input, defs);
  if (s.anyOf) {
    const opts = s.anyOf.map((x) => (x.type === "null" ? z.null() : zodFromJsonSchema(x, defs)));
    return opts.length === 1 ? opts[0] : z.union(opts as [z.ZodType, z.ZodType, ...z.ZodType[]]);
  }
  if (s.const !== undefined) return z.literal(s.const as string | number | boolean);
  if (s.enum) {
    const vals = s.enum.filter((v): v is string => typeof v === "string");
    return vals.length === s.enum.length && vals.length > 0 ? z.enum(vals as [string, ...string[]]) : z.any();
  }
  const t = Array.isArray(s.type) ? s.type[0] : s.type;
  switch (t) {
    case "integer":
    case "number": {
      let n = t === "integer" ? z.number().int("Must be a whole number") : z.number();
      if (s.minimum !== undefined) n = n.min(s.minimum, `Must be at least ${s.minimum}`);
      if (s.maximum !== undefined) n = n.max(s.maximum, `Must be at most ${s.maximum}`);
      if (s.exclusiveMinimum !== undefined) n = n.gt(s.exclusiveMinimum, `Must be greater than ${s.exclusiveMinimum}`);
      if (s.exclusiveMaximum !== undefined) n = n.lt(s.exclusiveMaximum, `Must be less than ${s.exclusiveMaximum}`);
      return n;
    }
    case "boolean":
      return z.boolean();
    case "string":
      return z.string();
    case "null":
      return z.null();
    case "array": {
      if (s.prefixItems) {
        const items = s.prefixItems.map((x) => zodFromJsonSchema(x, defs));
        return z.tuple(items as [z.ZodType, ...z.ZodType[]]);
      }
      let a = z.array(s.items ? zodFromJsonSchema(s.items, defs) : z.any());
      if (s.minItems !== undefined) a = a.min(s.minItems, `Needs at least ${s.minItems}`);
      if (s.maxItems !== undefined) a = a.max(s.maxItems, `At most ${s.maxItems}`);
      return a;
    }
    case "object": {
      if (!s.properties) {
        const ap = s.additionalProperties;
        return z.record(z.string(), typeof ap === "object" ? zodFromJsonSchema(ap, defs) : z.any());
      }
      const req = new Set(s.required ?? []);
      const shape: Record<string, z.ZodType> = {};
      for (const [k, v] of Object.entries(s.properties)) {
        const f = zodFromJsonSchema(v, defs);
        shape[k] = req.has(k) ? f : f.optional();
      }
      const obj = z.object(shape);
      return s.additionalProperties === false ? obj.strict() : obj;
    }
    default:
      return z.any();
  }
}

/** Flatten zod issues into "a.b.0.c" -> message for inline display. */
export function issuesByPath(err: z.ZodError): Record<string, string> {
  const out: Record<string, string> = {};
  for (const i of err.issues) {
    const k = i.path.map(String).join(".");
    if (!(k in out)) out[k] = i.message;
  }
  return out;
}

/** Default value for a schema (its `default`, else an empty value of its type). */
export function defaultFor(input: JsonSchema, defs: Defs): unknown {
  const s = resolve(input, defs);
  if (s.default !== undefined) return structuredClone(s.default);
  if (s.anyOf) return null;
  const t = Array.isArray(s.type) ? s.type[0] : s.type;
  if (t === "object" && s.properties) {
    return Object.fromEntries(Object.entries(s.properties).map(([k, v]) => [k, defaultFor(v, defs)]));
  }
  if (t === "array") return [];
  if (t === "boolean") return false;
  if (t === "number" || t === "integer") return s.minimum ?? 0;
  if (s.enum) return s.enum[0];
  return "";
}
