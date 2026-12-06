/**
 * Copilot conversation state. Live answers stream from the API; when the API
 * or model is unavailable the dock switches to recorded mode, which replays
 * real conversations captured by scripts/record_copilot.py, always labelled.
 */
import { create } from "zustand";
import { copilotStatus, CopilotHttpError, loadRecording, streamChat } from "./stream";
import type { CopilotEvent, CopilotFootnote, CopilotStatus } from "./types";

export type Step = { name: string; status: "started" | "done" | "error" };
export type Proposal = { proposal_id: string; summary: string[]; scenario: Record<string, unknown> };
export type RunRef = { run_id: string; status: "running" | "completed" | "failed"; seeds?: number };

export type Msg = {
  id: string;
  role: "user" | "assistant";
  text: string;
  pending?: boolean;
  statusText?: string;
  kind?: string;
  footnotes?: CopilotFootnote[];
  steps?: Step[];
  proposals?: Proposal[];
  runs?: RunRef[];
  reason?: string;
  error?: string;
  recorded?: { model: string; recorded_at: string };
};

export type Mode = "checking" | "live" | "recorded";

type State = {
  open: boolean;
  mode: Mode;
  status: CopilotStatus | null;
  messages: Msg[];
  busy: boolean;
  setOpen: (v: boolean) => void;
  checkStatus: () => Promise<void>;
  send: (text: string) => Promise<void>;
  replay: (id: string) => Promise<void>;
  reset: () => void;
};

let seq = 0;
const nid = () => `m${Date.now().toString(36)}${(seq++).toString(36)}`;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function applyEvent(m: Msg, e: CopilotEvent): Msg {
  switch (e.type) {
    case "status":
      return { ...m, statusText: e.text };
    case "tool": {
      const steps = [...(m.steps ?? [])];
      const i = steps.findIndex((s) => s.name === e.name && s.status === "started");
      if (e.status === "started" || i < 0) steps.push({ name: e.name, status: e.status });
      else steps[i] = { name: e.name, status: e.status };
      return { ...m, steps };
    }
    case "proposal":
      return { ...m, proposals: [...(m.proposals ?? []), { proposal_id: e.proposal_id, summary: e.summary, scenario: e.scenario }] };
    case "run": {
      const runs = (m.runs ?? []).filter((r) => r.run_id !== e.run_id);
      return { ...m, runs: [...runs, { run_id: e.run_id, status: e.status, seeds: e.seeds }] };
    }
    case "final":
      return { ...m, pending: false, text: e.text, kind: e.kind, footnotes: e.footnotes, reason: e.reason, statusText: undefined };
    case "error":
      return { ...m, pending: false, error: e.message, kind: "error", statusText: undefined };
  }
}

export const useCopilot = create<State>((set, get) => {
  const patch = (id: string, f: (m: Msg) => Msg) => set((s) => ({ messages: s.messages.map((m) => (m.id === id ? f(m) : m)) }));
  return {
    open: false,
    mode: "checking",
    status: null,
    messages: [],
    busy: false,
    setOpen: (open) => {
      set({ open });
      if (open && get().mode === "checking") void get().checkStatus();
    },
    checkStatus: async () => {
      try {
        const st = await copilotStatus();
        set({ status: st, mode: st.available ? "live" : "recorded" });
      } catch {
        set({ status: null, mode: "recorded" });
      }
    },
    send: async (text) => {
      const q = text.trim();
      if (!q || get().busy) return;
      const history = get()
        .messages.filter((m) => !m.pending && !m.recorded && m.text && !m.error)
        .map((m) => ({ role: m.role, content: m.text }));
      const aid = nid();
      set((s) => ({ busy: true, messages: [...s.messages, { id: nid(), role: "user", text: q }, { id: aid, role: "assistant", text: "", pending: true, statusText: "Thinking…" }] }));
      try {
        await streamChat(q, history, (e) => patch(aid, (m) => applyEvent(m, e)));
        patch(aid, (m) => (m.pending ? { ...m, pending: false, error: m.error ?? "The answer stream ended early." } : m));
      } catch (err) {
        const offline = !(err instanceof CopilotHttpError);
        patch(aid, (m) => ({ ...m, pending: false, kind: "error", error: offline ? "Can't reach the KerbIQ API. Recorded answers are available below." : (err as Error).message }));
        if (offline) set({ mode: "recorded" });
      } finally {
        set({ busy: false });
      }
    },
    replay: async (id) => {
      if (get().busy) return;
      set({ busy: true });
      const rec = await loadRecording(id);
      if (!rec) {
        set({ busy: false });
        return;
      }
      const aid = nid();
      const recorded = { model: rec.model, recorded_at: rec.recorded_at };
      set((s) => ({ messages: [...s.messages, { id: nid(), role: "user", text: rec.question, recorded }, { id: aid, role: "assistant", text: "", pending: true, recorded }] }));
      const reduced = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      for (const e of rec.events) {
        patch(aid, (m) => applyEvent(m, e));
        if (!reduced) await sleep(e.type === "final" ? 0 : 280);
      }
      set({ busy: false });
    },
    reset: () => set({ messages: [] }),
  };
});
