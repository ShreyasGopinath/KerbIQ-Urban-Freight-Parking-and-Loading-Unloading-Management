/** Event stream from POST /copilot/chat (kerbiq/copilot/agent.py). */
export type CopilotFootnote = { id: string; source: string };

export type CopilotEvent =
  | { type: "status"; text: string }
  | { type: "tool"; name: string; status: "started" | "done" | "error" }
  | { type: "proposal"; ok: true; proposal_id: string; summary: string[]; scenario: Record<string, unknown> }
  | { type: "run"; run_id: string; status: "running" | "completed" | "failed"; seeds?: number }
  | { type: "final"; kind: "answer" | "refusal" | "clarification" | "blocked" | "fallback"; text: string; footnotes: CopilotFootnote[]; verified: boolean; reason?: string }
  | { type: "error"; code: string; message: string };

export type CopilotStatus = { available: boolean; model: string | null; provider: string | null; run_seeds: number };

/** A real conversation recorded by scripts/record_copilot.py (played back offline, labelled). */
export type CopilotRecording = {
  id: string;
  question: string;
  model: string;
  provider: string | null;
  recorded_at: string;
  events: CopilotEvent[];
};
export type RecordingIndex = { recordings: { id: string; question: string; model: string; recorded_at: string }[] };

export const TOOL_LABEL: Record<string, string> = {
  propose_scenario: "Validating scenario",
  run_scenario: "Running simulation",
  compare_runs: "Comparing runs",
  get_bay_stats: "Reading bay statistics",
  get_pareto_summary: "Reading the Pareto front",
};
