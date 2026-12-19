import React from 'react';
import { ReliefLogo } from './ReliefLogo';

interface BrandLoadingScreenProps {
  label?: string;
  sublabel?: string;
  variant?: 'fullscreen' | 'panel' | 'inline';
  className?: string;
}

export const BrandLoadingScreen: React.FC<BrandLoadingScreenProps> = ({
  label = 'Loading geospatial workspace',
  sublabel,
  variant = 'fullscreen',
  className = '',
}) => {
  if (variant === 'inline') {
    return (
      <div
        role="status"
        aria-live="polite"
        className={`r360-loader-fade inline-flex items-center gap-2 text-xs text-[var(--text-secondary)] ${className}`}
      >
        <ReliefLogo size={22} spinning />
        <span>{label}</span>
      </div>
    );
  }

  if (variant === 'panel') {
    return (
      <div
        role="status"
        aria-live="polite"
        className={`r360-panel r360-loader-fade flex flex-col items-center justify-center gap-3.5 rounded-xl p-8 text-center ${className}`}
      >
        <ReliefLogo size={46} spinning />
        <div className="space-y-1">
          <div className="text-xs font-semibold tracking-tight text-[var(--text-primary)]">
            {label}
          </div>
          {sublabel && <div className="text-[11px] text-[var(--text-muted)]">{sublabel}</div>}
        </div>
      </div>
    );
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className={`r360-loader-fade flex h-full min-h-[260px] w-full flex-col items-center justify-center gap-4 bg-[var(--bg-canvas)] p-6 text-center ${className}`}
    >
      <ReliefLogo size={60} spinning />

      <div className="space-y-1">
        <div className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[var(--text-primary)]">
          RELIEF<span className="text-[#183D2B] dark:text-[var(--accent-secondary)]">360</span>
        </div>
        <div className="text-xs font-medium text-[var(--text-secondary)]">{label}</div>
        {sublabel && <div className="text-[11px] text-[var(--text-muted)]">{sublabel}</div>}
      </div>

      <div className="h-[2px] w-36 overflow-hidden rounded-full bg-[var(--bg-muted)]">
        <div className="h-full w-1/2 rounded-full bg-[#183D2B] dark:bg-[var(--accent-primary)] animate-pulse" />
      </div>
    </div>
  );
};
