import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// Next.js + React + React Hooks (rules-of-hooks, exhaustive-deps) + jsx-a11y + typescript-eslint.
export default defineConfig([
  ...nextVitals,
  ...nextTs,
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts", "lib/api-types.ts", "test-results/**", "playwright-report/**"]),
]);
