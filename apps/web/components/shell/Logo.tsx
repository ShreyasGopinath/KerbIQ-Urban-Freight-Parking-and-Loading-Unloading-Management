/** Wordmark: a kerb line split into bays, one of them occupied (raised). */
export function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <svg width="28" height="20" viewBox="0 0 28 20" aria-hidden className="shrink-0">
        <rect x="1" y="15" width="26" height="2" rx="1" fill="#2dd4bf" opacity="0.35" />
        <rect x="2" y="11" width="6" height="3" rx="1" fill="#2dd4bf" opacity="0.55" />
        <rect x="11" y="4" width="6" height="10" rx="1.2" fill="#6ee7a0" />
        <rect x="20" y="11" width="6" height="3" rx="1" fill="#2dd4bf" opacity="0.55" />
      </svg>
      <div className="leading-none">
        <div className="text-[15px] font-semibold tracking-tight text-ink">KerbIQ</div>
        <div className="mt-0.5 hidden text-micro text-ink-2 2xl:block">Commercial Street, Shivajinagar</div>
      </div>
    </div>
  );
}
