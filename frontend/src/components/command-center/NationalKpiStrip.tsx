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
  active_disasters: <AlertTriangle className="h-3.5 w-3.5 text-[#8F252D]" />,
  people_affected: <Users className="h-3.5 w-3.5 text-[#183D2B] dark:text-[#A5AAA6]" />,
  critical_alerts: <Bell className="h-3.5 w-3.5 text-[#8F252D]" />,
  active_rescue_teams: <Shield className="h-3.5 w-3.5 text-[#24563B] dark:text-[#FFFFFF]" />,
  operational_hospitals: <Building2 className="h-3.5 w-3.5 text-[#24563B] dark:text-[#FFFFFF]" />,
  active_relief_shelters: <Home className="h-3.5 w-3.5 text-[#183D2B] dark:text-[#A5AAA6]" />,
};

const PRIORITY_IDS = [
  'active_disasters',
  'critical_alerts',
  'active_rescue_teams',
  'people_affected',
];

function getCompactSublabel(card: KpiCard): string {
  const desc = (card.description || '').trim();
  if (card.status === 'unavailable' || /^unavailable/i.test(desc)) {
    return 'Unavailable';
  }
  if (/not configured|no raster|requires permitted/i.test(desc)) {
    return 'Dataset pending';
  }
  if (desc.length <= 24) {
    return desc;
  }
  const firstClause = desc.split(/[—·.;]/)[0]?.trim() || desc;
  return firstClause.length <= 24 ? firstClause : `${firstClause.slice(0, 22).trim()}…`;
}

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
      <div className="r360-badge-critical flex items-center justify-between gap-3 rounded-lg px-4 py-2.5 text-xs">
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
      <section aria-label="National Situation Overview" className="space-y-1.5" aria-busy="true">
        <BrandLoadingScreen variant="inline" label="Synchronizing national situation metrics..." />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
          {Array.from({ length: maxCards }).map((_, idx) => (
            <div key={idx} className="r360-panel h-[68px] animate-pulse rounded-lg px-3 py-2">
              <div className="h-2.5 w-24 rounded bg-[var(--bg-muted)]" />
              <div className="mt-3 flex items-center justify-between">
                <div className="h-5 w-14 rounded bg-[var(--bg-muted)]" />
                <div className="h-2.5 w-16 rounded bg-[var(--bg-muted)]" />
              </div>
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
    <section aria-label="National Situation Overview" className="space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[var(--text-muted)]">
        <div className="flex items-center gap-2">
          <span className="font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Key Situation Indicators
          </span>
          {overview?.data_scope.has_demo_data && <ProvenanceBadge isDemo />}
        </div>
        <div className="flex items-center gap-3 font-mono-data">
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

      <div
        className={`grid grid-cols-2 gap-2.5 ${
          expanded ? 'lg:grid-cols-6' : 'lg:grid-cols-4'
        }`}
      >
        {visibleKpis.map((card) => {
          const clickable = Boolean(card.detail_route && onCardClick);
          const sublabel = getCompactSublabel(card);
          return (
            <button
              key={card.id}
              type="button"
              disabled={!clickable}
              title={card.description}
              onClick={() => clickable && onCardClick?.(card)}
              className={`group flex flex-col justify-between rounded-lg border border-t-2 px-3 py-2 text-left shadow-sm transition-all duration-150 bg-[#F5F5F2] border-[#DCDFD9] dark:bg-[#202321] dark:border-[#2D312E] ${
                card.severity === 'critical'
                  ? 'border-t-[#8F252D] dark:border-t-[#8F252D]'
                  : 'border-t-[#183D2B] dark:border-t-[#24563B]'
              } ${
                clickable
                  ? 'cursor-pointer hover:border-[#24563B] dark:hover:border-[#A5AAA6]'
                  : 'cursor-default'
              }`}
            >
              <div className="flex items-center justify-between gap-1.5">
                <span className="flex min-w-0 items-center gap-1.5 text-[11px] font-medium text-[var(--text-secondary)]">
                  <span className="shrink-0">
                    {KPI_ICONS[card.id] || (
                      <Activity className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                    )}
                  </span>
                  <span className="truncate">{card.label}</span>
                </span>
                <div className="flex shrink-0 items-center gap-1">
                  {card.severity === 'critical' && (
                    <span className="h-1.5 w-1.5 rounded-full bg-[#8F252D]" />
                  )}
                  {card.is_demo && (
                    <span className="r360-badge-warning rounded px-1 py-0.2 text-[8px] font-semibold">
                      DEMO
                    </span>
                  )}
                  {clickable && (
                    <ArrowRight className="h-3 w-3 text-[var(--text-muted)] opacity-0 transition-opacity group-hover:opacity-100" />
                  )}
                </div>
              </div>

              <div className="mt-1.5 flex items-baseline justify-between gap-2">
                <div className="font-mono-data text-xl font-semibold leading-none tracking-tight text-[var(--text-primary)] sm:text-2xl">
                  {card.display_value}
                </div>
                <span className="truncate max-w-[58%] text-right text-[10px] text-[var(--text-muted)]">
                  {sublabel}
                </span>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
};
