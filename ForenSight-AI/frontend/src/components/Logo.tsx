import React from "react";

interface LogoProps {
  compact?: boolean;
}

export const Logo: React.FC<LogoProps> = ({ compact = false }) => (
  <div className="flex items-center gap-2.5 select-none">
    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-accent/30 bg-accent/10">
      <svg viewBox="0 0 32 32" className="h-5 w-5" fill="none" aria-hidden="true">
        <path
          d="M16 3L5.5 7.2V15.2C5.5 21.8 10 26.8 16 29C22 26.8 26.5 21.8 26.5 15.2V7.2L16 3Z"
          stroke="#38BDF8"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <circle cx="15" cy="14.5" r="4.2" stroke="#F1F5F9" strokeWidth="1.9" />
        <path d="M18.2 17.7L21.3 20.8" stroke="#A78BFA" strokeWidth="2.1" strokeLinecap="round" />
      </svg>
    </div>
    {!compact && (
      <div className="leading-tight min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="text-sm font-semibold tracking-tight text-textPrimary">ForenSight</span>
          <span className="rounded border border-ai/30 bg-ai/10 px-1 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-ai">
            AI
          </span>
        </div>
        <p className="truncate text-[10px] text-textSecondary">Preserve Evidence. Explain Findings.</p>
      </div>
    )}
  </div>
);
