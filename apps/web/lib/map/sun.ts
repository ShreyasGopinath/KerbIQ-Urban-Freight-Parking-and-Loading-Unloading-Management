/** Ambient daylight model for the basemap tint (pure; no map dependency). */
import { SUN } from "./visual";

const smooth = (x: number) => {
  const c = Math.min(1, Math.max(0, x));
  return c * c * (3 - 2 * c);
};

/** Daylight in [0,1] and golden-hour warmth in [0,1] at simulated time t (s since midnight). */
export function lightAt(t: number): { day: number; golden: number } {
  const half = SUN.twilightS / 2;
  const day = Math.min(smooth((t - (SUN.riseS - half)) / SUN.twilightS), smooth((SUN.setS + half - t) / SUN.twilightS));
  const near = Math.min(Math.abs(t - SUN.riseS), Math.abs(t - SUN.setS));
  const golden = Math.exp(-((near / (SUN.twilightS * 0.9)) ** 2));
  return { day, golden };
}

