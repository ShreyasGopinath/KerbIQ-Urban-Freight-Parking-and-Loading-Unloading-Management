"use client";
/**
 * Policy Lab builder state, shared across pages so the Pareto Explorer can
 * hand a policy to the Lab and navigation can warn about unsaved edits.
 */
import { create } from "zustand";
import type { ScenarioDoc } from "@/lib/api/types";

interface LabState {
  draft: ScenarioDoc | null;
  /** Where the draft came from (preset name, Pareto trial, …), for the header. */
  origin: string | null;
  /** Edited since it was loaded or last run. */
  dirty: boolean;
  /** A navigation held back because of unsaved edits (shown as an inline banner). */
  pendingHref: string | null;
  load: (draft: ScenarioDoc, origin: string) => void;
  edit: (draft: ScenarioDoc) => void;
  markClean: () => void;
  hold: (href: string | null) => void;
}

export const useLab = create<LabState>()((set) => ({
  draft: null,
  origin: null,
  dirty: false,
  pendingHref: null,
  load: (draft, origin) => set({ draft, origin, dirty: false, pendingHref: null }),
  edit: (draft) => set({ draft, dirty: true }),
  markClean: () => set({ dirty: false }),
  hold: (pendingHref) => set({ pendingHref }),
}));
