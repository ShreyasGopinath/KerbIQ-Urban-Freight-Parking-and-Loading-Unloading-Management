"use client";
/**
 * Cinematic Demo Mode player. Mounted once (app providers) so it survives
 * route changes. Per step: navigate, wait for the screen, run the scripted
 * actions (run, clock, camera path, highlight), show the resolved caption,
 * then auto-advance. Esc exits, Space pauses, ←/→ change step. Numbers in
 * captions come from the API or the offline demo bundle (lib/demo/script.ts).
 */
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ChevronLeft, ChevronRight, Pause, Play, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api/client";
import { resolveTemplate, type CameraKey, type DemoAction, type DemoStep } from "@/lib/demo/script";
import { useDemo } from "@/lib/demo/store";
import { useLab } from "@/lib/store/lab";
import { playhead, seek, setRate, type PlaybackRate, PLAYBACK_RATES } from "@/lib/store/playhead";
import { useUi } from "@/lib/store/ui";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function waitFor(cond: () => boolean, timeoutMs = 15000): Promise<boolean> {
  const t0 = performance.now();
  while (!cond()) {
    if (performance.now() - t0 > timeoutMs) return false;
    await sleep(100);
  }
  return true;
}

async function flyPath(keys: CameraKey[], reduced: boolean, cancelled: () => boolean) {
  const map = window.__kerbiq?.map;
  if (!map) return;
  if (reduced) {
    const k = keys[keys.length - 1];
    map.jumpTo({ center: k.center, zoom: k.zoom, pitch: k.pitch, bearing: k.bearing });
    return;
  }
  for (const k of keys) {
    if (cancelled()) return;
    if (k.durationMs <= 0) {
      map.jumpTo({ center: k.center, zoom: k.zoom, pitch: k.pitch, bearing: k.bearing });
      continue;
    }
    map.easeTo({ center: k.center, zoom: k.zoom, pitch: k.pitch, bearing: k.bearing, duration: k.durationMs, easing: (x) => x * x * (3 - 2 * x) });
    await sleep(k.durationMs);
  }
}

async function runAction(a: DemoAction, reduced: boolean, cancelled: () => boolean) {
  switch (a.type) {
    case "loadRun":
      useUi.getState().loadRun(a.runId, a.scenario);
      await waitFor(() => !!document.querySelector('[data-testid="day-strip"]'));
      break;
    case "seek":
      await waitFor(() => playhead.getState().end > playhead.getState().start + 3600);
      seek(a.t);
      break;
    case "rate": {
      const r = PLAYBACK_RATES.find((x) => x >= a.rate) ?? PLAYBACK_RATES[PLAYBACK_RATES.length - 1];
      setRate(r as PlaybackRate);
      break;
    }
    case "play":
      playhead.setState({ playing: true });
      break;
    case "pause":
      playhead.setState({ playing: false });
      break;
    case "cameraPath":
      await waitFor(() => !!window.__kerbiq?.map.loaded());
      await flyPath(a.keyframes, reduced, cancelled);
      break;
    case "labPreset":
      useLab.getState().load(await api.scenario(a.name), a.name);
      break;
    case "highlight": {
      await waitFor(() => !!document.querySelector(`[data-testid="${a.testId}"]`), 8000);
      const el = document.querySelector<HTMLElement>(`[data-testid="${a.testId}"]`);
      el?.classList.add("demo-highlight");
      el?.scrollIntoView({ block: "nearest", behavior: reduced ? "auto" : "smooth" });
      break;
    }
  }
}

function clearHighlights() {
  document.querySelectorAll(".demo-highlight").forEach((e) => e.classList.remove("demo-highlight"));
}

export function DemoController() {
  const { active, script, index, paused, go, togglePause, exit } = useDemo();
  const router = useRouter();
  const pathname = usePathname();
  const reduced = useReducedMotion() ?? false;
  const step: DemoStep | null = active && script ? script.steps[index] ?? null : null;
  const [caption, setCaption] = useState<{ id: string; body: string; figures: { label: string; value: string }[] } | null>(null);
  const [ready, setReady] = useState<string | null>(null);
  const remaining = useRef(0);

  // Enter step: navigate, run actions, resolve caption.
  useEffect(() => {
    if (!step) return;
    let cancelled = false;
    const isCancelled = () => cancelled;
    clearHighlights();
    const target = step.route;
    const here = window.location.pathname + window.location.search;
    if (here !== target) router.push(target);
    void (async () => {
      const body = await resolveTemplate(step.caption.body);
      const figures = step.copilot ? await Promise.all(step.copilot.figures.map(async (f) => ({ label: f.label, value: await resolveTemplate(f.template) }))) : [];
      if (!cancelled) setCaption({ id: step.id, body, figures });
      await waitFor(() => window.location.pathname === target.split("?")[0], 10000);
      await sleep(300);
      for (const a of step.actions) {
        if (cancelled) return;
        await runAction(a, reduced, isCancelled);
      }
      if (!cancelled) {
        remaining.current = step.durationMs;
        setReady(step.id);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [step, router, reduced]);

  // Auto-advance once the step's actions are done (pausable).
  useEffect(() => {
    if (!step || ready !== step.id || paused) return;
    const t0 = performance.now();
    const h = setTimeout(() => go(index + 1), remaining.current);
    return () => {
      clearTimeout(h);
      remaining.current = Math.max(0, remaining.current - (performance.now() - t0));
    };
  }, [step, ready, paused, go, index]);

  // Keys take priority over the replay shortcuts while the demo runs.
  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      const k = e.key;
      if (!["Escape", " ", "ArrowRight", "ArrowLeft"].includes(k)) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (k === "Escape") {
        playhead.setState({ playing: false });
        clearHighlights();
        exit();
      } else if (k === " ") {
        togglePause();
        playhead.setState((s) => ({ playing: !s.playing }));
      } else if (k === "ArrowRight") go(index + 1);
      else go(index - 1);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [active, exit, togglePause, go, index]);

  useEffect(() => {
    if (!active) clearHighlights();
  }, [active]);

  if (!step || !script) return null;
  const shown = caption?.id === step.id ? caption : null;
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-[calc(var(--spacing-dock)+var(--spacing-gutter)*2)] z-[60] flex justify-center px-gutter print:hidden" data-testid="demo-overlay" data-step={step.id} data-pathname={pathname}>
      <AnimatePresence mode="wait">
        <motion.section
          key={step.id}
          role="region"
          aria-label={`Demo step ${index + 1} of ${script.steps.length}: ${step.caption.title}`}
          aria-live="polite"
          initial={reduced ? false : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
          className="glass-strong pointer-events-auto w-full max-w-2xl rounded-[var(--radius-panel)] p-4"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="num text-micro text-ink-2">{index + 1} / {script.steps.length}</p>
              <h2 className="text-lg font-semibold tracking-tight text-ink">{step.caption.title}</h2>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <button type="button" onClick={() => go(index - 1)} disabled={index === 0} aria-label="Previous step (←)" className="grid size-8 place-items-center rounded-control text-ink-2 hover:text-ink disabled:opacity-35"><ChevronLeft className="size-4" /></button>
              <button type="button" onClick={() => { togglePause(); playhead.setState((s) => ({ playing: !s.playing })); }} aria-label={paused ? "Resume (Space)" : "Pause (Space)"} className="grid size-8 place-items-center rounded-control text-ink-2 hover:text-ink">{paused ? <Play className="size-4" /> : <Pause className="size-4" />}</button>
              <button type="button" onClick={() => go(index + 1)} aria-label="Next step (→)" className="grid size-8 place-items-center rounded-control text-ink-2 hover:text-ink"><ChevronRight className="size-4" /></button>
              <button type="button" onClick={() => { playhead.setState({ playing: false }); exit(); }} aria-label="Exit demo (Esc)" className="grid size-8 place-items-center rounded-control text-ink-2 hover:text-ink" data-testid="demo-exit"><X className="size-4" /></button>
            </div>
          </div>
          <p className="mt-1 text-ui text-ink-2" data-testid="demo-caption">{shown ? shown.body : "…"}</p>
          {step.copilot ? (
            <div className="mt-3 rounded-[12px] border border-line-strong p-3" data-testid="demo-copilot">
              <p className="text-micro font-medium text-stress">Copilot, coming in Phase 7. No AI answer is generated here.</p>
              <p className="mt-1 text-ink">“{step.copilot.question}”</p>
              <p className="mt-2 text-micro text-ink-2">Figures it would draw on (simulated, contribution to double-parking change):</p>
              <dl className="num mt-1 grid grid-cols-[1fr_auto] gap-x-4 text-micro">
                {(shown?.figures ?? []).map((f) => (
                  <div key={f.label} className="contents"><dt className="text-ink-2">{f.label}</dt><dd className="text-right text-ink">{f.value}</dd></div>
                ))}
              </dl>
            </div>
          ) : null}
          <div className="mt-3 flex gap-1" aria-hidden>
            {script.steps.map((s, i) => <span key={s.id} className={`h-1 flex-1 rounded-full ${i <= index ? "bg-flow" : "bg-white/10"}`} />)}
          </div>
          <p className="mt-1.5 text-[10.5px] text-ink-2">Esc exits, Space pauses, ← → change step.{paused ? " Paused." : ""}</p>
        </motion.section>
      </AnimatePresence>
    </div>
  );
}
