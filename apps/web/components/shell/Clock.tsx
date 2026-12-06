"use client";
/** Simulated-time clock. Written straight to the DOM from the playhead (no re-renders). */
import { useEffect, useRef } from "react";
import { playhead } from "@/lib/store/playhead";
import { clock } from "@/lib/time";

export function Clock({ className }: { className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    let shown = "";
    const paint = () => {
      const s = clock(playhead.getState().t);
      if (s !== shown && ref.current) ref.current.textContent = shown = s;
    };
    paint();
    return playhead.subscribe(paint);
  }, []);
  return (
    <div className={className} aria-label="Simulated time of day">
      <span ref={ref} className="num text-clock font-medium text-ink" data-testid="clock">
        06:00
      </span>
      <span className="ml-1.5 text-micro text-ink-2">sim</span>
    </div>
  );
}
