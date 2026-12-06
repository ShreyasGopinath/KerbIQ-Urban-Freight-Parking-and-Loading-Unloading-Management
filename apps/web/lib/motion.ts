/** Shared motion presets (framer-motion). Reduced motion is honoured globally via MotionConfig. */
import type { Transition } from "framer-motion";

export const EASE_OUT_QUINT = [0.22, 1, 0.36, 1] as const;

export const panelSpring: Transition = { type: "spring", stiffness: 380, damping: 36, mass: 0.9 };
export const fadeQuick: Transition = { duration: 0.14, ease: EASE_OUT_QUINT };
export const countUp: Transition = { duration: 0.9, ease: EASE_OUT_QUINT };

/** Panels slide in from the edge they are docked to. */
export const panelFrom = {
  left: { initial: { opacity: 0, x: -16 }, animate: { opacity: 1, x: 0 } },
  right: { initial: { opacity: 0, x: 16 }, animate: { opacity: 1, x: 0 } },
  top: { initial: { opacity: 0, y: -12 }, animate: { opacity: 1, y: 0 } },
  bottom: { initial: { opacity: 0, y: 16 }, animate: { opacity: 1, y: 0 } },
} as const;
