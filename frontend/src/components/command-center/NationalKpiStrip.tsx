import React, { useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bell,
  Building2,
  Home,
  Shield,
  Users,
} from 'lucide-react';
import type { KpiCard, NationalOverviewResponse } from '../../types/relief360';
import { BrandLoadingScreen } from '../brand';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../StatusBadges';

interface NationalKpiStripProps {
  overview: NationalOverviewResponse | null;
  loading: boolean;
  error: string | null;
  maxCards?: number;
  onCardClick?: (card: KpiCard) => void;
  onRetry?: () => void;
}

const KPI_ICONS: Record<string, React.ReactNode> = {
  active_disasters: <AlertTriangle className="h-4 w-4 text-[#8F252D] dark:text-[#FF7A85]" />,
  people_affected: <Users className="h-4 w-4 text-[#183D2B] dark:text-[#B8B8FF]" />,
  critical_alerts: <Bell className="h-4 w-4 text-[#8F252D] dark:text-[#FF7A85]" />,
  active_rescue_teams: <Shield className="h-4 w-4 text-[#24563B] dark:text-[#B9F0D7]" />,
  operational_hospitals: <Building2 className="h-4 w-4 text-[#24563B] dark:text-[#C9E8FF]" />,
  active_relief_shelters: <Home className="h-4 w-4 text-[#183D2B] dark:text-[#B9F0D7]" />,
};

const PRIORITY_IDS = [
  'active_disasters',
  'critical_alerts',
  'active_rescue_teams',
  'people_affected',
];

export const NationalKpiStrip: React.FC<NationalKpiStripProps> = ({
  overview,
  loading,
  error,
  maxCards = 4,
  onCardClick,
  onRetry,
}) => {
  const [expanded, setExpanded] = useState(false);

  if (error) {
    return (
      <div className="r360-badge-critical flex items-center justify-between gap-3 rounded-lg px-4 py-3 text-xs">
        <EmptyOrUnavailableState
          title="National Situation Overview Unavailable"
          description={error}
          tone="error"
        />
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="r360-badge-critical shrink-0 rounded-md px-3 py-1.5 text-xs font-medium hover:opacity-85"
          >
            Retry
          </button>
        )}
      </div>
    );
  }

  if (loading && !overview) {
    return (
      <section aria-label="National Situation Overview" className="space-y-3" aria-busy="true">
        <BrandLoadingScreen variant="inline" label="Synchronizing national situation metrics..." />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: maxCards }).map((_, idx) => (
            <div
              key={idx}
              className="r360-panel h-28 animate-pulse rounded-xl p-4"
            >
              <div className="h-3 w-24 rounded bg-[var(--bg-muted)]" />
              <div className="mt-4 h-7 w-16 rounded bg-[var(--bg-muted)]" />
              <div className="mt-3 h-2.5 w-3/4 rounded bg-[var(--bg-muted)]" />
            </div>
          ))}
        </div>
      </section>
    );
  }

  const allKpis = overview?.kpis || [];
  if (allKpis.length === 0) {
    return (
      <EmptyOrUnavailableState
        title="National Overview Not Loaded"
        description="No national situation telemetry records returned by backend."
      />
    );
  }

  const sorted = [...allKpis].sort((a, b) => {
    const ia = PRIORITY_IDS.indexOf(a.id);
    const ib = PRIORITY_IDS.indexOf(b.id);
    if (ia === -1 && ib === -1) return 0;
    if (ia === -1) return 1;
    if (ib === -1) return -1;
    return ia - ib;
  });

  const visibleKpis = expanded || sorted.length <= maxCards ? sorted : sorted.slice(0, maxCards);
  const hiddenCount = Math.max(0, sorted.length - maxCards);

  return (
    <section aria-label="National Situation Overview" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
        <div className="flex items-center gap-2">
          <span className="font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Key Situation Indicators
          </span>
          {overview?.data_scope.has_demo_data && <ProvenanceBadge isDemo />}
        </div>
        <div className="flex items-center gap-3 font-mono-data text-[10px]">
          {overview?.last_updated && (
            <span>Synced {new Date(overview.last_updated).toLocaleTimeString()}</span>
          )}
          {hiddenCount > 0 && (
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              className="font-sans text-[11px] font-medium text-[var(--accent-text)] hover:underline"
            >
              {expanded ? 'Show top 4 metrics' : `+${hiddenCount} more metrics`}
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {visibleKpis.map((card) => {
          const clickable = Boolean(card.detail_route && onCardClick);
          return (
            <button
              key={card.id}
              type="button"
              disabled={!clickable}
              onClick={() => clickable && onCardClick?.(card)}
              className={`group flex flex-col justify-between rounded-xl border border-t-2 p-4 text-left shadow-sm transition-all duration-150 bg-[#F5F5F2] border-[#DCDFD9] dark:bg-[#19182D] dark:border-[#2A2948] ${
                card.severity === 'critical'
                  ? 'border-t-[#8F252D] dark:border-t-[#FF7A85]'
                  : 'border-t-[#183D2B] dark:border-t-[#6866FF]'
              } ${
                clickable
                  ? 'cursor-pointer hover:border-[#24563B] dark:hover:border-[#B8B8FF]'
                  : 'cursor-default'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-xs font-medium text-[var(--text-secondary)]">
                  {KPI_ICONS[card.id] || <Activity className="h-4 w-4 text-[var(--accent-text)]" />}
                  <span>{card.label}</span>
                </span>
                <div className="flex items-center gap-1.5">
                  {card.severity === 'critical' && (
                    <span className="h-2 w-2 rounded-full bg-[#8F252D] dark:bg-[#FF7A85]" />
                  )}
                  {card.is_demo && (
                    <span className="r360-badge-warning rounded px-1.5 py-0.5 text-[9px] font-semibold">
                      DEMO
                    </span>
                  )}
                </div>
              </div>

              <div className="my-3 flex items-baseline justify-between gap-2">
                <div className="font-mono-data text-3xl font-semibold tracking-tight text-[var(--text-primary)]">
                  {card.display_value}
                </div>
                {clickable && (
                  <ArrowRight className="h-3.5 w-3.5 text-[var(--text-muted)] opacity-0 transition-opacity group-hover:opacity-100" />
                )}
              </div>

              <p className="line-clamp-1 text-[11px] text-[var(--text-muted)]">
                {card.description}
              </p>
            </button>
          );
        })}
      </div>
    </section>
  );
};
