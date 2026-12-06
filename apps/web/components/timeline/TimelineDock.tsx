"use client";
/**
 * Replay dock: play/pause, speed stepper (1x-600x, smooth ramp), the
 * delivery-day strip, and global keyboard shortcuts:
 *   Space play/pause · ←/→ ±5 min · Shift+←/→ ±1 h · +/− speed · Home/End
 * The live speed readout and clock are written to the DOM, not React state.
 */
import { Minus, Pause, Play, Plus } from "lucide-react";
import { useReducedMotion } from "framer-motion";
import { useEffect, useRef } from "react";
import { Glass } from "@/components/panels/Glass";
import { Clock } from "@/components/shell/Clock";
import { Skeleton } from "@/components/states/Skeleton";
import { usePlayhead } from "@/lib/replay/live";
import { useReplay } from "@/lib/replay/ReplayProvider";
import {
  PLAYBACK_RATES,
  playhead,
  seek,
  startPlaybackLoop,
  stepRate,
  togglePlay,
  type PlayheadState,
} from "@/lib/store/playhead";
import { DayStrip } from "./DayStrip";

const selPlaying = (s: PlayheadState) => s.playing;
const selRate = (s: PlayheadState) => s.rate;

const fmtRate = (r: number) => (r < 10 ? r.toFixed(1).replace(/\.0$/, "") : Math.round(r).toString());

/** Live speed readout: shows the ramping effective speed while it eases. */
function RateReadout() {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    let shown = "";
    const paint = () => {
      const s = fmtRate(playhead.getState().effectiveRate) + "×";
      if (s !== shown && ref.current) ref.current.textContent = shown = s;
    };
    paint();
    return playhead.subscribe(paint);
  }, []);
  return <span ref={ref} className="num min-w-[3.25rem] text-center text-ui font-medium text-ink" data-testid="rate" />;
}

function useShortcuts(enabled: boolean, binS: number) {
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (el.closest("input,select,textarea,[contenteditable=true]") || e.metaKey || e.ctrlKey || e.altKey) return;
      const t = playhead.getState().t;
      switch (e.key) {
        case " ":
          if (el.closest("button,[role=switch],[role=radio],[role=tab]")) return; // let the control handle Space
          togglePlay();
          break;
        case "ArrowRight":
          seek(t + (e.shiftKey ? 3600 : binS));
          break;
        case "ArrowLeft":
          seek(t - (e.shiftKey ? 3600 : binS));
          break;
        case "+":
        case "=":
          stepRate(1);
          break;
        case "-":
        case "_":
          stepRate(-1);
          break;
        case "Home":
          seek(playhead.getState().start);
          break;
        case "End":
          seek(playhead.getState().end);
          break;
        default:
          return;
      }
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled, binS]);
}

export function TimelineDock() {
  const { timeseries, runId, outputsLoading, runLoading } = useReplay();
  const playing = usePlayhead(selPlaying);
  const rate = usePlayhead(selRate);
  useEffect(() => startPlaybackLoop(), []);
  // Reduced motion: speed changes apply instantly instead of ramping.
  const reduced = useReducedMotion() ?? false;
  useEffect(() => {
    playhead.setState({ instantRamp: reduced });
  }, [reduced]);
  const ready = !!timeseries && timeseries.bins.length > 0;
  useShortcuts(ready, timeseries?.bin_s ?? 300);
  const minRate = rate === PLAYBACK_RATES[0];
  const maxRate = rate === PLAYBACK_RATES[PLAYBACK_RATES.length - 1];

  return (
    <Glass from="bottom" data-testid="timeline" className="flex items-center gap-3 px-3 py-2.5 sm:gap-4 sm:px-4" aria-label="Replay timeline" role="group">
      <button
        type="button"
        onClick={togglePlay}
        disabled={!ready}
        aria-label={playing ? "Pause replay (Space)" : "Play replay (Space)"}
        aria-keyshortcuts="Space"
        data-testid="play"
        className="grid size-10 shrink-0 place-items-center rounded-full bg-flow text-[#04201c] transition-[filter,opacity] hover:brightness-110 disabled:opacity-40"
      >
        {playing ? <Pause className="size-4" fill="currentColor" /> : <Play className="ml-0.5 size-4" fill="currentColor" />}
      </button>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="mb-1 flex items-baseline justify-between gap-3">
          <span className="flex min-w-0 items-baseline gap-2 text-micro">
            <span className="font-medium text-ink">Delivery day</span>
            <span className="hidden truncate text-ink-2 sm:inline">
              bars: trips started per 5 min
              <span className="ml-2 inline-block size-2 rounded-[2px] bg-block align-middle" aria-hidden /> double-parked
              <span className="ml-2 inline-block size-2 rounded-[2px] bg-ok align-middle" aria-hidden /> loading-bay use
            </span>
          </span>
          <Clock className="flex items-baseline sm:hidden" />
        </div>
        {ready ? (
          <DayStrip bins={timeseries.bins} binS={timeseries.bin_s} />
        ) : runId && (outputsLoading || runLoading) ? (
          <div role="status" aria-label="Loading timeline">
            <Skeleton className="h-[56px] w-full" />
            <div className="h-[18px]" />
          </div>
        ) : (
          <div className="flex h-[74px] items-center justify-center rounded-[6px] border border-dashed border-line text-micro text-ink-2">
            No run loaded
          </div>
        )}
      </div>
      <div className="flex shrink-0 flex-col items-center gap-1">
        <div role="group" aria-label="Playback speed" className="flex items-center rounded-control bg-white/[0.04] p-0.5">
          <button
            type="button"
            onClick={() => stepRate(-1)}
            disabled={minRate}
            aria-label="Slower (minus key)"
            aria-keyshortcuts="-"
            className="grid size-7 place-items-center rounded-[6px] text-ink-2 hover:text-ink disabled:opacity-35"
          >
            <Minus className="size-3.5" />
          </button>
          <RateReadout />
          <button
            type="button"
            onClick={() => stepRate(1)}
            disabled={maxRate}
            aria-label="Faster (plus key)"
            aria-keyshortcuts="+"
            className="grid size-7 place-items-center rounded-[6px] text-ink-2 hover:text-ink disabled:opacity-35"
          >
            <Plus className="size-3.5" />
          </button>
        </div>
        <span className="hidden text-[10px] text-ink-2 lg:block" title="Space play or pause. Arrows step 5 minutes, Shift+arrows 1 hour. Plus and minus change speed.">
          Space, ← →, + −
        </span>
      </div>
    </Glass>
  );
}
