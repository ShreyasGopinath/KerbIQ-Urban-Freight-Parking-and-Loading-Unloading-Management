"use client";
/**
 * Component-level error boundary for the WebGL map (next/error catchError).
 * Keeps panels usable if the map throws, and offers a retry.
 */
import { catchError, type ErrorInfo } from "next/error";
import { ErrorPanel } from "@/components/states/ErrorPanel";

function MapFallback(_props: object, { error, retry }: ErrorInfo) {
  return (
    <div className="absolute inset-0 flex items-center justify-center bg-ground p-6">
      <div className="glass-strong w-full max-w-sm rounded-[var(--radius-panel)]" data-testid="map-error">
        <ErrorPanel
          title="The map stopped rendering"
          error={error instanceof Error ? error : new Error(`${String(error)}. WebGL2 may be unavailable in this browser.`)}
          onRetry={retry}
        />
      </div>
    </div>
  );
}

export const MapErrorBoundary = catchError(MapFallback);
