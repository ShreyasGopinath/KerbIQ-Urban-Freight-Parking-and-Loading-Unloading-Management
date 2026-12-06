"use client";
/**
 * Transient playhead. Simulation time changes every animation frame, so it is
 * NOT React state: it lives in a vanilla store that components read through
 * refs/subscriptions and write straight to the DOM or to deck.gl. Only coarse
 * derived values (5-minute bin, occupancy signature) trigger React renders.
 */
import { createStore } from "zustand/vanilla";

/** Selectable speeds: simulated seconds per real second. */
export const PLAYBACK_RATES = [1, 10, 30, 60, 180, 600] as const;
export type PlaybackRate = (typeof PLAYBACK_RATES)[number];
/** Time constant (s) of the exponential ramp between speeds. */
const RATE_RAMP_TAU_S = 0.35;

export interface PlayheadState {
  /** Simulated seconds since midnight. */
  t: number;
  start: number;
  end: number;
  playing: boolean;
  /** Selected speed (simulated seconds per wall-clock second). */
  rate: PlaybackRate;
  /** Speed actually applied this frame; eases toward `rate` (smooth ramp). */
  effectiveRate: number;
  /** Ramp disabled (prefers-reduced-motion): speed changes apply instantly. */
  instantRamp: boolean;
}

export const playhead = createStore<PlayheadState>()(() => ({
  t: 6 * 3600,
  start: 6 * 3600,
  end: 18 * 3600,
  playing: false,
  rate: 60,
  effectiveRate: 60,
  instantRamp: false,
}));

export const seek = (t: number) => {
  const { start, end } = playhead.getState();
  playhead.setState({ t: Math.min(end, Math.max(start, t)) });
};

export const setWindow = (start: number, end: number) =>
  playhead.setState((s) => ({ start, end, t: Math.min(end, Math.max(start, s.t)) }));

export const togglePlay = () =>
  playhead.setState((s) => ({
    playing: !s.playing,
    // Restart from the beginning if play is pressed at the end of the day.
    t: !s.playing && s.t >= s.end ? s.start : s.t,
  }));

export const setRate = (rate: PlaybackRate) =>
  playhead.setState((s) => ({ rate, effectiveRate: s.instantRamp ? rate : s.effectiveRate }));

/** Step the selected speed up (+1) or down (-1) through PLAYBACK_RATES. */
export const stepRate = (dir: 1 | -1) => {
  const i = PLAYBACK_RATES.indexOf(playhead.getState().rate);
  const j = Math.min(PLAYBACK_RATES.length - 1, Math.max(0, i + dir));
  setRate(PLAYBACK_RATES[j]);
};

let raf = 0;
let last = 0;
/** Starts the single rAF loop that advances time while playing. Idempotent. */
export function startPlaybackLoop(): () => void {
  if (raf) return () => {};
  const tick = (now: number) => {
    const s = playhead.getState();
    if (last) {
      const wall = Math.min((now - last) / 1000, 0.25);
      // Ease the applied speed toward the selected one (log-space feels even across 1x..600x).
      let eff = s.effectiveRate;
      if (eff !== s.rate) {
        const k = s.instantRamp ? 1 : 1 - Math.exp(-wall / RATE_RAMP_TAU_S);
        eff = Math.exp(Math.log(eff) + (Math.log(s.rate) - Math.log(eff)) * k);
        if (Math.abs(eff - s.rate) / s.rate < 0.01) eff = s.rate;
      }
      if (s.playing) {
        const t = s.t + wall * eff;
        if (t >= s.end) playhead.setState({ t: s.end, playing: false, effectiveRate: eff });
        else playhead.setState({ t, effectiveRate: eff });
      } else if (eff !== s.effectiveRate) {
        playhead.setState({ effectiveRate: eff });
      }
    }
    last = now;
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
  return () => {
    cancelAnimationFrame(raf);
    raf = 0;
    last = 0;
  };
}
