/** Circular progress (seeds completed / total), indeterminate while 0 are done. */
export function ProgressRing({ done, total, status }: { done: number; total: number; status: string }) {
  const r = 18;
  const c = 2 * Math.PI * r;
  const frac = total > 0 ? done / total : 0;
  const spinning = status !== "completed" && status !== "failed" && done === 0;
  return (
    <div
      role="progressbar"
      aria-label="Simulation progress"
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={done}
      aria-valuetext={`${done} of ${total} seeds`}
      className="relative size-12 shrink-0"
      data-testid="progress-ring"
    >
      <svg viewBox="0 0 44 44" className={spinning ? "size-12 animate-spin" : "size-12"} style={spinning ? { animationDuration: "1.2s" } : undefined}>
        <circle cx="22" cy="22" r={r} fill="none" stroke="rgb(148 226 236 / 0.15)" strokeWidth="4" />
        <circle
          cx="22"
          cy="22"
          r={r}
          fill="none"
          stroke={status === "failed" ? "var(--color-block)" : "var(--color-flow)"}
          strokeWidth="4"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={spinning ? c * 0.75 : c * (1 - frac)}
          transform="rotate(-90 22 22)"
          style={{ transition: "stroke-dashoffset 300ms cubic-bezier(0.22,1,0.36,1)" }}
        />
      </svg>
      <span className="num absolute inset-0 grid place-items-center text-[10px] text-ink">
        {done}/{total}
      </span>
    </div>
  );
}
