import React from 'react';
import { ArrowRight } from 'lucide-react';
import type { KpiCard } from '../../types/relief360';

interface OperationalMetricCardProps {
  card: KpiCard;
  icon?: React.ReactNode;
  sublabel?: string;
  onClick?: (card: KpiCard) => void;
  compact?: boolean;
  dense?: boolean;
}

const SEVERITY_ACCENT: Record<string, string> = {
  critical: 'border-t-[#8F252D] dark:border-t-[#8F252D]',
  high: 'border-t-[#C2410C] dark:border-t-[#F97316]',
  moderate: 'border-t-[#A16207] dark:border-t-[#EAB308]',
  normal: 'border-t-[#183D2B] dark:border-t-[#24563B]',
  unavailable: 'border-t-[#A5AAA6] dark:border-t-[#2D312E]',
};

const SEVERITY_DOT: Record<string, string> = {
  critical: 'bg-[#8F252D]',
  high: 'bg-[#C2410C] dark:bg-[#F97316]',
  moderate: 'bg-[#A16207] dark:bg-[#EAB308]',
  normal: 'bg-[#24563B]',
  unavailable: 'bg-[#A5AAA6]',
};

export const OperationalMetricCard: React.FC<OperationalMetricCardProps> = ({
  card,
  icon,
  sublabel,
  onClick,
  compact = false,
  dense = false,
}) => {
  const clickable = Boolean(card.detail_route && onClick);
  const sev = card.severity || 'normal';

  return (
    <button
      type="button"
      disabled={!clickable}
      title={card.description}
      onClick={() => clickable && onClick?.(card)}
      className={`group flex w-full min-w-0 flex-col justify-between border border-[#DCDFD9] border-t-2 bg-[#F5F5F2] text-left shadow-sm transition-colors duration-150 dark:border-[#2D312E] dark:bg-[#202321] ${
        SEVERITY_ACCENT[sev] || SEVERITY_ACCENT.normal
      } ${dense ? 'rounded-lg px-3 py-2' : compact ? 'rounded-xl p-3.5' : 'rounded-xl p-4'} ${
        clickable
          ? 'cursor-pointer hover:border-[#24563B] dark:hover:border-[#A5AAA6]'
          : 'cursor-default'
      }`}
    >
      <div className="flex items-center justify-between gap-1.5">
        <span
          className={`flex min-w-0 items-center gap-1.5 font-medium text-[var(--text-secondary)] ${
            dense ? 'text-[11px]' : 'text-xs'
          }`}
        >
          {icon}
          <span className="truncate">{card.label}</span>
        </span>
        <div className="flex shrink-0 items-center gap-1">
          {sev !== 'normal' && sev !== 'unavailable' && (
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 rounded-full ${SEVERITY_DOT[sev] || SEVERITY_DOT.normal}`}
            />
          )}
          {card.is_demo && (
            <span className="r360-badge-warning rounded px-1 py-0.5 text-[8px] font-semibold">
              DEMO
            </span>
          )}
          {clickable && dense && (
            <ArrowRight className="h-3 w-3 shrink-0 text-[var(--text-muted)] opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100" />
          )}
        </div>
      </div>

      <div
        className={`${
          dense ? 'mt-1.5 flex items-baseline justify-between gap-2' : compact ? 'my-2 flex items-baseline justify-between gap-2' : 'my-3 flex items-baseline justify-between gap-2'
        }`}
      >
        <div
          className={`font-mono-data font-semibold leading-none tracking-tight text-[var(--text-primary)] ${
            dense ? 'text-xl' : compact ? 'text-2xl' : 'text-3xl'
          }`}
        >
          {card.display_value}
        </div>
        {dense ? (
          <span className="max-w-[58%] truncate text-right text-[10px] text-[var(--text-muted)]">
            {sublabel || card.description}
          </span>
        ) : (
          clickable && (
            <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)] opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100" />
          )
        )}
      </div>

      {!dense && (
        <p className="line-clamp-1 text-[11px] text-[var(--text-muted)]">
          {sublabel || card.description}
        </p>
      )}
    </button>
  );
};
