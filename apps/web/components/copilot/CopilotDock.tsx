"use client";
/**
 * Policy Copilot dock: a right-hand drawer (full-screen sheet on phones) over
 * any screen. Live mode streams verified answers from the API; recorded mode
 * replays real, labelled conversations when the API or model is unavailable.
 */
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Bot, Loader2, RotateCcw, Send, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { loadRecordings } from "@/lib/copilot/stream";
import { useCopilot } from "@/lib/copilot/store";
import SUGGESTED from "@/lib/copilot/suggested.json";
import type { RecordingIndex } from "@/lib/copilot/types";
import { panelSpring } from "@/lib/motion";
import { CopilotMessage } from "./CopilotMessage";

export function CopilotButton() {
  const open = useCopilot((s) => s.open);
  const setOpen = useCopilot((s) => s.setOpen);
  return (
    <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} aria-controls="copilot-dock" className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-control border border-line-strong px-2.5 text-ink hover:bg-white/5" data-testid="copilot-toggle">
      <Bot className="size-4 text-flow" aria-hidden /> <span className="hidden sm:inline">Copilot</span>
      <span className="sr-only sm:hidden">Open Policy Copilot</span>
    </button>
  );
}

function ModeBadge() {
  const mode = useCopilot((s) => s.mode);
  const status = useCopilot((s) => s.status);
  if (mode === "checking") return <span className="text-micro text-ink-2">Connecting…</span>;
  if (mode === "live") return <span className="num truncate text-micro text-ink-2" title={`${status?.model} via ${status?.provider}`}>Live · {status?.model}</span>;
  return <span className="text-micro font-medium text-stress" data-testid="copilot-mode-recorded">Recorded answers only (not live)</span>;
}

export function CopilotDock() {
  const { open, setOpen, mode, messages, busy, send, replay, reset } = useCopilot();
  const reduced = useReducedMotion() ?? false;
  const [draft, setDraft] = useState("");
  const [recs, setRecs] = useState<RecordingIndex | null | undefined>(undefined);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const headRef = useRef<HTMLHeadingElement>(null);
  const live = mode === "live";

  useEffect(() => {
    if (open && mode === "recorded" && recs === undefined) void loadRecordings().then(setRecs);
  }, [open, mode, recs]);

  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    (live ? inputRef.current : headRef.current)?.focus();
    return () => {
      if (opener && document.contains(opener)) opener.focus();
    };
    // Focus once per opening, not on mode changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  // Once the live service is confirmed, move focus from the heading to the input.
  useEffect(() => {
    if (open && live && document.activeElement === headRef.current) inputRef.current?.focus();
  }, [open, live]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: reduced ? "auto" : "smooth" });
  }, [messages, reduced]);

  const submit = () => {
    const t = draft.trim();
    if (!t || !live || busy) return;
    setDraft("");
    void send(t);
  };
  const recorded = new Set(recs?.recordings.map((r) => r.id) ?? []);

  return (
    <AnimatePresence>
      {open ? (
        <motion.aside
          id="copilot-dock"
          role="dialog"
          aria-modal="false"
          aria-labelledby="copilot-h"
          data-testid="copilot-dock"
          initial={reduced ? false : { opacity: 0, x: 24 }}
          animate={{ opacity: 1, x: 0 }}
          exit={reduced ? { opacity: 0 } : { opacity: 0, x: 24 }}
          transition={panelSpring}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              e.stopPropagation();
              setOpen(false);
            }
          }}
          style={{ background: "rgb(9 26 34)" }}
          className="glass-strong fixed inset-0 z-50 flex flex-col overflow-hidden md:inset-auto md:top-[calc(var(--spacing-gutter)*2+var(--spacing-topbar))] md:right-gutter md:bottom-gutter md:w-[28rem] md:rounded-[var(--radius-panel)] print:hidden"
        >
          <header className="flex items-start justify-between gap-2 border-b border-line px-4 py-3">
            <div className="min-w-0">
              <h2 id="copilot-h" ref={headRef} tabIndex={-1} className="flex items-center gap-1.5 font-semibold text-ink outline-none"><Bot className="size-4 text-flow" aria-hidden /> Policy Copilot</h2>
              <ModeBadge />
            </div>
            <div className="flex shrink-0 gap-1">
              {messages.length ? (
                <button type="button" onClick={reset} disabled={busy} aria-label="Clear conversation" className="grid size-8 place-items-center rounded-control text-ink-2 hover:text-ink disabled:opacity-40"><RotateCcw className="size-4" /></button>
              ) : null}
              <button type="button" onClick={() => setOpen(false)} aria-label="Close Copilot (Esc)" className="grid size-8 place-items-center rounded-control text-ink-2 hover:text-ink" data-testid="copilot-close"><X className="size-4" /></button>
            </div>
          </header>

          <div ref={listRef} className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-3" aria-live="polite" aria-busy={busy}>
            {messages.length === 0 ? (
              <div className="space-y-3" data-testid="copilot-empty">
                <p className="text-ink-2">
                  Ask a what-if about kerb policy on Commercial Street. The Copilot proposes validated scenarios, runs the
                  simulation, and explains results using only computed numbers; every figure is checked and footnoted.
                </p>
                {mode === "checking" ? (
                  <p className="flex items-center gap-1.5 text-ink-2" role="status"><Loader2 className="size-4 animate-spin" aria-hidden /> Checking the Copilot service…</p>
                ) : null}
                {mode === "recorded" ? (
                  <p className="rounded-[10px] border border-stress/40 p-2.5 text-micro text-ink-2" role="status">
                    The live Copilot is unavailable (API offline or no model key configured).{" "}
                    {recs === undefined ? "Loading recorded answers…" : recorded.size ? "You can replay recorded answers from real runs below; they are labelled as recordings." : "No recorded answers yet: run scripts/record_copilot.py with a model key to capture some."}
                  </p>
                ) : null}
                <div>
                  <p className="mb-1 text-micro text-ink-2">Try asking</p>
                  <ul className="space-y-1.5">
                    {SUGGESTED.map((s) => {
                      const canReplay = recorded.has(s.id);
                      const enabled = mode === "live" || canReplay;
                      return (
                        <li key={s.id}>
                          <button type="button" disabled={!enabled || busy} onClick={() => (live ? void send(s.text) : void replay(s.id))} className="w-full rounded-[10px] border border-line px-3 py-2 text-left text-ink hover:border-line-strong hover:bg-white/[0.04] disabled:opacity-45" data-testid={`copilot-suggest-${s.id}`}>
                            {s.text}
                            {!live && canReplay ? <span className="block text-[10.5px] text-stress">Replay recording</span> : null}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              </div>
            ) : (
              messages.map((m) => <CopilotMessage key={m.id} m={m} live={live} />)
            )}
          </div>

          <form className="border-t border-line p-3" onSubmit={(e) => { e.preventDefault(); submit(); }}>
            <label htmlFor="copilot-input" className="sr-only">Ask the Copilot</label>
            <div className="flex items-end gap-2">
              <textarea
                id="copilot-input"
                ref={inputRef}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
                disabled={!live}
                maxLength={2000}
                rows={2}
                placeholder={live ? "What if we… (Enter to send)" : "Live Copilot unavailable"}
                className="min-h-10 flex-1 resize-none rounded-control border border-line-strong bg-white/[0.04] px-3 py-2 text-ink placeholder:text-ink-2 focus-visible:border-flow focus-visible:outline-2 focus-visible:outline-flow disabled:opacity-50"
                data-testid="copilot-input"
              />
              <button type="submit" disabled={!live || busy || !draft.trim()} aria-label="Send" className="grid size-10 place-items-center rounded-control bg-flow text-[#04201c] hover:brightness-110 disabled:opacity-40" data-testid="copilot-send">
                {busy ? <Loader2 className="size-4 animate-spin" /> : <Send className="size-4" />}
              </button>
            </div>
            <p className="mt-1 text-[10.5px] text-ink-2">Answers use only simulated results for Commercial Street. Don&apos;t paste passwords or keys.</p>
          </form>
        </motion.aside>
      ) : null}
    </AnimatePresence>
  );
}
