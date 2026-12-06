"use client";
/**
 * Two-layer validation of a builder draft:
 *  1. zod (from the API's JSON schemas), instantly, per field;
 *  2. the API's own validator (cross-field rules such as min <= max price),
 *     debounced, shown as a message list.
 */
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api/client";
import { useScenarios } from "@/lib/api/hooks";
import type { ScenarioDoc } from "@/lib/api/types";
import { issuesByPath, zodFromJsonSchema, type Defs, type JsonSchema } from "@/lib/schema/zodFromJsonSchema";

export function useSchemas() {
  const sc = useScenarios();
  return useMemo(() => {
    const d = sc.data;
    if (!d) return null;
    const root = d.json_schema as JsonSchema;
    const defs = (root.$defs ?? {}) as Defs;
    return {
      defs,
      enforcement: defs["EnforcementOverride"],
      bayOverride: defs["BayOverride"],
      policies: d.policy_schemas as Record<string, JsonSchema>,
      types: Object.keys(d.policy_schemas ?? {}),
    };
  }, [sc.data]);
}

export function useScenarioValidation(draft: ScenarioDoc | null) {
  const schemas = useSchemas();
  const fieldErrors = useMemo(() => {
    if (!draft || !schemas) return {};
    const errs: Record<string, string> = {};
    if (!draft.name?.trim()) errs["name"] = "Give the scenario a name";
    else if (!/^[A-Za-z0-9_-]{1,64}$/.test(draft.name)) errs["name"] = "Use letters, digits, _ or - (no spaces)";
    draft.policies.forEach((p, i) => {
      const s = schemas.policies[p.type];
      if (!s) return;
      const r = zodFromJsonSchema(s, (s.$defs ?? {}) as Defs).safeParse(p.params);
      if (!r.success) {
        for (const [k, m] of Object.entries(issuesByPath(r.error))) errs[`policies.${i}.params${k ? "." + k : ""}`] = m;
      }
    });
    if (draft.enforcement && schemas.enforcement) {
      const r = zodFromJsonSchema(schemas.enforcement, schemas.defs).safeParse(draft.enforcement);
      if (!r.success) for (const [k, m] of Object.entries(issuesByPath(r.error))) errs[`enforcement${k ? "." + k : ""}`] = m;
    }
    if (draft.bay_overrides?.length && schemas.bayOverride) {
      const z1 = zodFromJsonSchema(schemas.bayOverride, schemas.defs);
      draft.bay_overrides.forEach((o, i) => {
        const r = z1.safeParse(o);
        if (!r.success) for (const [k, m] of Object.entries(issuesByPath(r.error))) errs[`bay_overrides.${i}${k ? "." + k : ""}`] = m;
      });
    }
    const seen = new Set<string>();
    draft.policies.forEach((p, i) => {
      if (seen.has(p.type)) errs[`policies.${i}`] = `${p.type} is already in this scenario`;
      seen.add(p.type);
    });
    return errs;
  }, [draft, schemas]);

  const [server, setServer] = useState<{ key: string; errors: string[] } | null>(null);
  const key = draft ? JSON.stringify(draft) : "";
  const locallyValid = !!draft && Object.keys(fieldErrors).length === 0;
  useEffect(() => {
    if (!locallyValid || !draft) return;
    const h = setTimeout(() => {
      api
        .validateScenario({ scenario: draft })
        .then((r) => setServer({ key, errors: r.valid ? [] : (r.errors ?? []).map(cleanPydantic) }))
        .catch((e: unknown) => setServer({ key, errors: [e instanceof Error ? e.message : String(e)] }));
    }, 400);
    return () => clearTimeout(h);
  }, [key, locallyValid, draft]);

  const serverErrors = server?.key === key ? server.errors : [];
  const checking = locallyValid && server?.key !== key;
  return { fieldErrors, serverErrors, checking, valid: locallyValid && !checking && serverErrors.length === 0 };
}

/** Pydantic messages are verbose; keep the human part of each error line. */
function cleanPydantic(msg: string): string {
  return msg
    .split("\n")
    .filter((l) => l.trim() && !l.includes("errors.pydantic.dev") && !/^\d+ validation error/.test(l))
    .map((l) => l.replace(/\[type=.*$/, "").replace(/^Value error, /, "").trim())
    .join(" ");
}

