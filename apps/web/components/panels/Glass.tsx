"use client";
import { motion, type HTMLMotionProps } from "framer-motion";
import { cn } from "@/lib/utils";
import { panelFrom, panelSpring } from "@/lib/motion";

type Edge = keyof typeof panelFrom;

/** Floating glass panel that enters from the edge it is docked to. */
export function Glass({ from = "top", className, ...rest }: HTMLMotionProps<"div"> & { from?: Edge }) {
  return (
    <motion.div
      initial={panelFrom[from].initial}
      animate={panelFrom[from].animate}
      transition={panelSpring}
      className={cn("glass pointer-events-auto", className)}
      {...rest}
    />
  );
}

export function PanelHeading({ children, aside }: { children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 px-4 pt-3.5 pb-2">
      <h2 className="text-ui font-semibold tracking-tight text-ink">{children}</h2>
      {aside ? <div className="text-micro text-ink-2">{aside}</div> : null}
    </div>
  );
}
