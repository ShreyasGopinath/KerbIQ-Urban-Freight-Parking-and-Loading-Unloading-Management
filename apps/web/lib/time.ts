/** Simulated seconds since midnight → "HH:MM". */
export function clock(t: number): string {
  const m = Math.floor(t / 60);
  return `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

/** Index of the time bin containing t, clamped to [0, n-1]. */
export function binIndex(t: number, start: number, binS: number, n: number): number {
  return Math.min(n - 1, Math.max(0, Math.floor((t - start) / binS)));
}
