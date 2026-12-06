"use client";
/**
 * UI state (React-rendered): which run is loaded, layer visibility, camera,
 * mobile sheet. Anything that changes every frame lives in ./playhead instead.
 */
import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { CameraPresetId } from "@/lib/map/camera";

export type LayerId = "roads" | "bays" | "stops" | "trips" | "traffic" | "pois";
export type SheetTab = "layers" | "kpis";

interface UiState {
  runId: string | null;
  scenario: string | null;
  layers: Record<LayerId, boolean>;
  camera: CameraPresetId;
  /** Bumped on every preset click so re-selecting the active preset re-frames the map. */
  cameraNonce: number;
  sheetOpen: boolean;
  sheetTab: SheetTab;
  /** Fewer background particles, shorter trails, static ripples. Persisted. */
  lowPower: boolean;
  /** Colour-blind-safe status palette (blue/orange instead of green/red). Persisted. */
  cvdPalette: boolean;
  setCvdPalette: (on: boolean) => void;
  /** Bay open in the Kerb Inspector. */
  inspectBay: string | null;
  inspect: (bayId: string | null) => void;
  setLowPower: (on: boolean) => void;
  loadRun: (runId: string, scenario: string) => void;
  selectScenario: (scenario: string) => void;
  toggleLayer: (id: LayerId) => void;
  setCamera: (id: CameraPresetId) => void;
  setSheet: (open: boolean, tab?: SheetTab) => void;
}

export const useUi = create<UiState>()(
  persist(
    (set) => ({
  runId: null,
  scenario: null,
  layers: { roads: true, bays: true, stops: true, trips: true, traffic: true, pois: true },
  lowPower: false,
  setLowPower: (lowPower) => set({ lowPower }),
  cvdPalette: false,
  setCvdPalette: (cvdPalette) => set({ cvdPalette }),
  inspectBay: null,
  inspect: (inspectBay) => set({ inspectBay }),
  camera: "overview",
  cameraNonce: 0,
  sheetOpen: false,
  sheetTab: "kpis",
  loadRun: (runId, scenario) => set({ runId, scenario, inspectBay: null }),
  selectScenario: (scenario) => set({ scenario }),
  toggleLayer: (id) => set((s) => ({ layers: { ...s.layers, [id]: !s.layers[id] } })),
  setCamera: (camera) => set((s) => ({ camera, cameraNonce: s.cameraNonce + 1 })),
  setSheet: (sheetOpen, tab) => set((s) => ({ sheetOpen, sheetTab: tab ?? s.sheetTab })),
    }),
    {
      name: "kerbiq-ui",
      version: 1,
      // Only durable preferences survive reloads; the loaded run does not.
      partialize: (s) => ({ lowPower: s.lowPower, layers: s.layers, cvdPalette: s.cvdPalette }),
      merge: (persisted, current) => {
        const p = (persisted ?? {}) as Partial<UiState>;
        return { ...current, ...p, layers: { ...current.layers, ...(p.layers ?? {}) } };
      },
    },
  ),
);
