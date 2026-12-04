export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <span className="relative flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-accent to-[#5b3fd0] shadow-[0_4px_16px_-4px_rgb(139_92_246/0.8)]">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden>
          <rect x="3" y="9" width="2.2" height="6" rx="1.1" fill="white" />
          <rect x="7.2" y="5" width="2.2" height="14" rx="1.1" fill="white" />
          <rect x="11.4" y="7.5" width="2.2" height="9" rx="1.1" fill="white" />
          <rect x="15.6" y="3.5" width="2.2" height="17" rx="1.1" fill="#22C55E" />
          <rect x="19.8" y="9.5" width="2.2" height="5" rx="1.1" fill="white" />
        </svg>
      </span>
      {!compact && (
        <span className="leading-tight">
          <span className="block text-sm font-semibold tracking-tight">AI Music Studio</span>
        </span>
      )}
    </span>
  );
}
