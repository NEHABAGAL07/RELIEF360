import React, { useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Bell,
  Building2,
  ClipboardList,
  Home,
  Shield,
  Users,
} from 'lucide-react';
import type { KpiCard, NationalOverviewResponse } from '../../types/relief360';
import { BrandLoadingScreen } from '../brand';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../StatusBadges';
import { OperationalMetricCard } from '../ui/OperationalMetricCard';

interface NationalKpiStripProps {
  overview: NationalOverviewResponse | null;
  loading: boolean;
  error: string | null;
  maxCards?: number;
  compactGrid?: boolean;
  onCardClick?: (card: KpiCard) => void;
  onRetry?: () => void;
}

export const KPI_ICONS: Record<string, React.ReactNode> = {
  active_disasters: <AlertTriangle className="h-4 w-4 shrink-0 text-[#8F252D]" />,
  critical_risk_zones: (
    <AlertTriangle className="h-4 w-4 shrink-0 text-[#C2410C] dark:text-[#F97316]" />
  ),
  people_affected: <Users className="h-4 w-4 shrink-0 text-[#183D2B] dark:text-[#A5AAA6]" />,
  critical_alerts: <Bell className="h-4 w-4 shrink-0 text-[#8F252D]" />,
  active_rescue_teams: <Shield className="h-4 w-4 shrink-0 text-[#24563B] dark:text-[#FFFFFF]" />,
  open_rescue_requests: (
    <ClipboardList className="h-4 w-4 shrink-0 text-[#C2410C] dark:text-[#F97316]" />
  ),
  operational_hospitals: <Building2 className="h-4 w-4 shrink-0 text-[#24563B] dark:text-[#FFFFFF]" />,
  active_relief_shelters: <Home className="h-4 w-4 shrink-0 text-[#183D2B] dark:text-[#A5AAA6]" />,
};

const DENSE_KPI_ICONS: Record<string, React.ReactNode> = {
  active_disasters: <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-[#8F252D]" />,
  critical_risk_zones: (
    <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-[#C2410C] dark:text-[#F97316]" />
  ),
  people_affected: <Users className="h-3.5 w-3.5 shrink-0 text-[#183D2B] dark:text-[#A5AAA6]" />,
  critical_alerts: <Bell className="h-3.5 w-3.5 shrink-0 text-[#8F252D]" />,
  active_rescue_teams: <Shield className="h-3.5 w-3.5 shrink-0 text-[#24563B] dark:text-[#FFFFFF]" />,
  open_rescue_requests: (
    <ClipboardList className="h-3.5 w-3.5 shrink-0 text-[#C2410C] dark:text-[#F97316]" />
  ),
  operational_hospitals: <Building2 className="h-3.5 w-3.5 shrink-0 text-[#24563B] dark:text-[#FFFFFF]" />,
  active_relief_shelters: <Home className="h-3.5 w-3.5 shrink-0 text-[#183D2B] dark:text-[#A5AAA6]" />,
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
  compactGrid = false,
  onCardClick,
  onRetry,
}) => {
  const [expanded, setExpanded] = useState(false);

  if (error) {
    return (
      <div className="r360-badge-critical flex items-center justify-between gap-3 rounded-xl px-3.5 py-2.5 text-xs">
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
      <section aria-label="National Situation Overview" className="space-y-2" aria-busy="true">
        {!compactGrid && (
          <BrandLoadingScreen variant="inline" label="Synchronizing national situation metrics..." />
        )}
        <div
          className={
            compactGrid
              ? 'grid grid-cols-2 gap-2.5'
              : 'grid grid-cols-2 gap-3 lg:grid-cols-4'
          }
        >
          {Array.from({ length: maxCards }).map((_, idx) => (
            <div
              key={idx}
              className={`r360-panel animate-pulse rounded-lg ${
                compactGrid ? 'h-[66px] px-3 py-2' : 'h-24 p-4'
              }`}
            >
              <div className="h-2.5 w-20 rounded bg-[var(--bg-muted)]" />
              <div className="mt-3 h-4 w-12 rounded bg-[var(--bg-muted)]" />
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
  const iconSet = compactGrid ? DENSE_KPI_ICONS : KPI_ICONS;

  return (
    <section
      aria-label="National Situation Overview"
      className={compactGrid ? 'r360-panel rounded-xl p-3 space-y-2' : 'space-y-2'}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[var(--text-muted)]">
        <div className="flex items-center gap-2">
          <span className="font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Key Situation Indicators
          </span>
          {overview?.data_scope.has_demo_data && <ProvenanceBadge isDemo />}
        </div>
        <div className="flex items-center gap-2.5 font-mono-data">
          {!compactGrid && overview?.last_updated && (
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
        className={
          compactGrid
            ? 'grid grid-cols-2 gap-2.5'
            : `grid grid-cols-2 gap-2.5 ${expanded ? 'lg:grid-cols-6' : 'lg:grid-cols-4'}`
        }
      >
        {visibleKpis.map((card) => (
          <OperationalMetricCard
            key={card.id}
            card={card}
            dense={compactGrid}
            sublabel={compactGrid ? getCompactSublabel(card) : undefined}
            icon={
              iconSet[card.id] || (
                <Activity
                  className={`${compactGrid ? 'h-3.5 w-3.5' : 'h-4 w-4'} shrink-0 text-[var(--accent-text)]`}
                />
              )
            }
            onClick={onCardClick}
          />
        ))}
      </div>
    </section>
  );
};
