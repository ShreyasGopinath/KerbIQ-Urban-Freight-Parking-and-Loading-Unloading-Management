"use client";
/** Route-level error boundary (Next 16: `retry` re-renders the segment). */
import { ErrorPanel } from "@/components/states/ErrorPanel";

export default function RouteError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <main className="grid h-dvh place-items-center bg-ground p-6">
      <div className="glass-strong w-full max-w-md rounded-[var(--radius-panel)]">
        <ErrorPanel title="KerbIQ hit an unexpected error" error={error} onRetry={retry} />
      </div>
    </main>
  );
}
