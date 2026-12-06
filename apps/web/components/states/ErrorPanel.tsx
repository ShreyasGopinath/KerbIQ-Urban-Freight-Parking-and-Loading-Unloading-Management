"use client";
import { AlertTriangle, RotateCw } from "lucide-react";

/** Inline error with a retry action. Says what failed and what to do. */
export function ErrorPanel({
  title,
  error,
  onRetry,
  compact = false,
}: {
  title: string;
  error: unknown;
  onRetry?: () => void;
  compact?: boolean;
}) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div role="alert" className={compact ? "px-4 pb-4" : "p-5"}>
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="mt-0.5 size-4 shrink-0 text-block-ink" aria-hidden />
        <div className="min-w-0 space-y-1">
          <p className="font-semibold text-ink">{title}</p>
          <p className="text-micro break-words text-ink-2">{msg}</p>
        </div>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 inline-flex h-8 items-center gap-1.5 rounded-control border border-line-strong px-3 text-ui text-ink transition-colors hover:bg-white/5"
        >
          <RotateCw className="size-3.5" aria-hidden />
          Try again
        </button>
      ) : null}
    </div>
  );
}
