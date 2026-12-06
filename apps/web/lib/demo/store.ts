"use client";
/** Demo Mode player state (global so it survives route changes). */
import { create } from "zustand";
import type { DemoScript } from "./script";

interface DemoState {
  script: DemoScript | null;
  active: boolean;
  index: number;
  paused: boolean;
  start: (script: DemoScript) => void;
  go: (i: number) => void;
  togglePause: () => void;
  exit: () => void;
}

export const useDemo = create<DemoState>()((set, get) => ({
  script: null,
  active: false,
  index: 0,
  paused: false,
  start: (script) => set({ script, active: true, index: 0, paused: false }),
  go: (i) => {
    const n = get().script?.steps.length ?? 0;
    if (i >= n) set({ active: false });
    else set({ index: Math.max(0, i), paused: false });
  },
  togglePause: () => set((s) => ({ paused: !s.paused })),
  exit: () => set({ active: false, paused: false }),
}));
