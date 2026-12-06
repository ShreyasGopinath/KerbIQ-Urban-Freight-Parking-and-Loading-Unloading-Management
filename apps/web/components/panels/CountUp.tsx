"use client";
/** Animated number readout (framer-motion). Writes to the DOM; respects reduced motion. */
import { animate, useReducedMotion } from "framer-motion";
import { useEffect, useRef } from "react";
import { countUp } from "@/lib/motion";

export function CountUp({ value, format, className }: { value: number; format: (n: number) => string; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const prev = useRef(value);
  const reduced = useReducedMotion();
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (reduced || prev.current === value) {
      el.textContent = format(value);
      prev.current = value;
      return;
    }
    const ctl = animate(prev.current, value, { ...countUp, onUpdate: (v) => (el.textContent = format(v)) });
    prev.current = value;
    return () => ctl.stop();
  }, [value, format, reduced]);
  return (
    <span ref={ref} className={className}>
      {format(value)}
    </span>
  );
}
