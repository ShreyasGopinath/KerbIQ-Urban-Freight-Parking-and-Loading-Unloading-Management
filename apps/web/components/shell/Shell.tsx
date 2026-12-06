"use client";
/**
 * App shell: full-bleed map with floating glass panels.
 * Desktop (≥ md): top bar, left layers panel, right KPI panel, bottom dock.
 * Mobile: top bar, then a bottom stack of sheet (Results | Layers) + dock.
 */
import { useState } from "react";
import { MapCanvas } from "@/components/map/MapCanvas";
import { MapErrorBoundary } from "@/components/map/MapErrorBoundary";
import { Glass, PanelHeading } from "@/components/panels/Glass";
import { KpiContent } from "@/components/panels/KpiContent";
import { LayersContent } from "@/components/panels/LayersContent";
import { MobileSheet } from "@/components/panels/MobileSheet";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorPanel } from "@/components/states/ErrorPanel";
import { TimelineDock } from "@/components/timeline/TimelineDock";
import { ReplayProvider, useReplay } from "@/lib/replay/ReplayProvider";
import { Clock } from "./Clock";
import { ScenarioControls } from "./ScenarioControls";
import { TopBar } from "./TopBar";
import { KerbInspector } from "@/components/inspector/KerbInspector";
import { useUi } from "@/lib/store/ui";

function ResultsHeading() {
  const { run } = useReplay();
  return (
    <PanelHeading aside={run ? run.scenario_name.replaceAll("_", " ") : undefined}>Results</PanelHeading>
  );
}

function Overlays() {
  const { runId, staticError, retryStatic } = useReplay();
  return (
    <>
      {staticError ? (
        <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center p-6">
          <Glass from="bottom" className="glass-strong w-full max-w-sm" data-testid="api-error">
            <ErrorPanel title="Couldn't load the study area" error={staticError} onRetry={retryStatic} />
          </Glass>
        </div>
      ) : runId === null ? (
        <EmptyState />
      ) : null}
    </>
  );
}

export function Shell() {
  // The Kerb Inspector drawer takes the Results column; hide Results (and its
  // controls, from the tab order) rather than stacking two panels.
  const inspecting = useUi((s) => s.inspectBay !== null);
  const [mapStatus, setMapStatus] = useState<{ s: "loading" | "ready" | "error" | "offline"; msg?: string }>({ s: "loading" });
  return (
    <ReplayProvider>
      <main id="main" tabIndex={-1} className="relative h-dvh w-full overflow-hidden bg-ground" data-map-status={mapStatus.s}>
        <MapErrorBoundary>
          <MapCanvas onStatus={(s, msg) => setMapStatus({ s, msg })} />
        </MapErrorBoundary>
        {/* Vignette keeps floating panels legible over bright tiles. */}
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(120%_90%_at_50%_45%,transparent_55%,rgb(6_18_26_/_0.75))]" />
        {mapStatus.s === "loading" ? (
          <p role="status" className="glass pointer-events-none absolute top-[calc(var(--spacing-topbar)+1.5rem)] left-1/2 z-10 -translate-x-1/2 px-3 py-1.5 text-micro text-ink-2">
            Loading basemap…
          </p>
        ) : null}
        {mapStatus.s === "offline" ? (
          <p role="status" className="glass absolute top-[calc(var(--spacing-topbar)+1.5rem)] left-1/2 z-10 -translate-x-1/2 px-3 py-1.5 text-micro text-ink-2" data-testid="offline-basemap">
            Offline basemap: study area only, no street names
          </p>
        ) : null}
        {mapStatus.s === "error" ? (
          <p role="status" className="glass absolute top-[calc(var(--spacing-topbar)+1.5rem)] left-1/2 z-10 -translate-x-1/2 px-3 py-1.5 text-micro text-stress">
            Basemap unavailable ({mapStatus.msg}). Data layers still work.
          </p>
        ) : null}

        {/* Below xl the dock spans the full width under the side panels (whose max height leaves room for it). */}
        <div className="pointer-events-none absolute inset-0 z-20">
          <TopBar right={<Clock className="hidden shrink-0 items-baseline sm:flex" />}>
            <ScenarioControls />
          </TopBar>

          <Glass
            from="left"
            className="absolute top-[calc(var(--spacing-gutter)*2+var(--spacing-topbar))] left-gutter hidden max-h-[calc(100%-var(--spacing-topbar)-var(--spacing-dock)-var(--spacing-gutter)*4-2rem)] xl:max-h-[calc(100%-var(--spacing-topbar)-var(--spacing-dock)-var(--spacing-gutter)*4)] w-panel-w overflow-y-auto md:block"
            aria-label="Map layers"
            role="complementary"
          >
            <PanelHeading>Layers</PanelHeading>
            <LayersContent />
          </Glass>

          <Glass
            from="right"
            className="absolute top-[calc(var(--spacing-gutter)*2+var(--spacing-topbar))] right-gutter hidden max-h-[calc(100%-var(--spacing-topbar)-var(--spacing-dock)-var(--spacing-gutter)*4-2rem)] xl:max-h-[calc(100%-var(--spacing-topbar)-var(--spacing-dock)-var(--spacing-gutter)*4)] w-kpi-w overflow-y-auto md:block"
            aria-label="Results"
            role="complementary"
            inert={inspecting}
            style={inspecting ? { visibility: "hidden" } : undefined}
          >
            <ResultsHeading />
            <KpiContent />
          </Glass>

          <div className="absolute right-gutter bottom-gutter left-gutter flex flex-col gap-2 xl:left-[calc(var(--spacing-panel-w)+var(--spacing-gutter)*2)] xl:right-[calc(var(--spacing-kpi-w)+var(--spacing-gutter)*2)]">
            <div className="md:hidden">
              <MobileSheet />
            </div>
            <TimelineDock />
          </div>
        </div>
        <div className="pointer-events-none absolute inset-0 z-40">
          <KerbInspector />
        </div>
        <Overlays />
      </main>
    </ReplayProvider>
  );
}
