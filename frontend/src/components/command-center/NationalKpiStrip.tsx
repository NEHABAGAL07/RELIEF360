import React from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Bell,
  Building2,
  Home,
  Minus,
  Shield,
  Users,
} from 'lucide-react';
import type { KpiCard, NationalOverviewResponse } from '../../types/relief360';
import { EmptyOrUnavailableState, ProvenanceBadge, SeverityBadge } from '../StatusBadges';

interface NationalKpiStripProps {
  overview: NationalOverviewResponse | null;
  loading: boolean;
  error: string | null;
  onCardClick?: (card: KpiCard) => void;
  onRetry?: () => void;
}

const KPI_ICONS: Record<string, React.ReactNode> = {
  active_disasters: <AlertTriangle className="h-4 w-4 text-red-600 dark:text-red-400" />,
  people_affected: <Users className="h-4 w-4 text-amber-600 dark:text-amber-400" />,
  critical_alerts: <Bell className="h-4 w-4 text-orange-600 dark:text-orange-400" />,
  active_rescue_teams: <Shield className="h-4 w-4 text-sky-600 dark:text-cyan-400" />,
  operational_hospitals: <Building2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />,
  active_relief_shelters: <Home className="h-4 w-4 text-teal-600 dark:text-teal-400" />,
};

const SEVERITY_ACCENTS: Record<string, string> = {
  critical: 'border-t-2 border-t-red-500',
  high: 'border-t-2 border-t-orange-500',
  moderate: 'border-t-2 border-t-amber-500',
  normal: 'border-t-2 border-t-cyan-500',
  unavailable: 'border-t-2 border-t-slate-600',
};

export const NationalKpiStrip: React.FC<NationalKpiStripProps> = ({
  overview,
  loading,
  error,
  onCardClick,
  onRetry,
}) => {
  if (error) {
    return (
      <div className="flex items-center justify-between gap-3 rounded border border-red-300 dark:border-red-500/40 bg-red-50/80 dark:bg-red-950/25 px-3 py-2 text-xs">
        <EmptyOrUnavailableState
          title="National Situation Overview Unavailable"
          description={error}
          tone="error"
        />
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="shrink-0 rounded border border-red-300 dark:border-red-400/50 bg-red-50 dark:bg-red-500/15 px-3 py-1.5 text-xs font-medium text-red-800 dark:text-red-200 hover:bg-red-100 dark:hover:bg-red-500/25"
          >
            Retry
          </button>
        )}
      </div>
    );
  }

  if (loading && !overview) {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-2.5" aria-busy="true">
        {Array.from({ length: 6 }).map((_, idx) => (
          <div
            key={idx}
            className="h-28 animate-pulse rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] p-3"
          >
            <div className="h-3 w-24 rounded bg-[var(--bg-muted)]" />
            <div className="mt-3 h-6 w-16 rounded bg-[var(--bg-muted)]" />
            <div className="mt-3 h-2.5 w-full rounded bg-[var(--bg-muted)]" />
          </div>
        ))}
      </div>
    );
  }

  const kpis = overview?.kpis || [];
  if (kpis.length === 0) {
    return (
      <EmptyOrUnavailableState
        title="National Overview Not Loaded"
        description="No national situation telemetry records returned by backend."
      />
    );
  }

  return (
    <section aria-label="National Situation Overview" className="space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
        <div className="flex items-center gap-2">
          <Activity className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
          <span className="font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            National Situation Overview
          </span>
          {overview?.data_scope.has_demo_data && <ProvenanceBadge isDemo />}
        </div>
        <div className="flex flex-wrap items-center gap-3 font-mono-data text-[10px]">
          {overview && (
            <span>
              Severity: {overview.severity_breakdown.critical || 0} crit ·{' '}
              {overview.severity_breakdown.high || 0} high ·{' '}
              {overview.severity_breakdown.moderate || 0} mod
            </span>
          )}
          {overview?.last_updated && (
            <span>Updated: {new Date(overview.last_updated).toLocaleTimeString()}</span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-2.5">
        {kpis.map((card) => {
          const clickable = Boolean(card.detail_route && onCardClick);
          return (
            <button
              key={card.id}
              type="button"
              disabled={!clickable}
              onClick={() => clickable && onCardClick?.(card)}
              className={`group flex flex-col justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] p-2.5 text-left backdrop-blur-sm transition-colors ${
                SEVERITY_ACCENTS[card.severity] || SEVERITY_ACCENTS.normal
              } ${
                clickable
                  ? 'cursor-pointer hover:border-[var(--accent-primary)] hover:bg-[var(--bg-hover)]'
                  : 'cursor-default'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <span className="flex items-center gap-1.5 text-[11px] font-medium text-[var(--text-secondary)]">
                  {KPI_ICONS[card.id] || <Activity className="h-4 w-4 text-sky-600 dark:text-cyan-400" />}
                  <span>{card.label}</span>
                </span>
                <div className="flex items-center gap-1 shrink-0">
                  {card.is_demo && (
                    <span className="rounded bg-purple-100 dark:bg-purple-500/20 px-1 py-0.5 text-[9px] font-semibold text-purple-800 dark:text-purple-200">
                      DEMO
                    </span>
                  )}
                  <SeverityBadge severity={card.severity} />
                </div>
              </div>

              <div className="my-2 flex items-baseline justify-between gap-2">
                <div className="font-mono-data text-2xl font-bold tracking-tight text-[var(--text-primary)]">
                  {card.display_value}
                </div>
                {card.trend && (
                  <span
                    className={`inline-flex items-center gap-0.5 text-[10px] font-medium ${
                      card.trend_direction === 'up'
                        ? 'text-amber-700 dark:text-amber-300'
                        : card.trend_direction === 'down'
                        ? 'text-emerald-700 dark:text-emerald-300'
                        : 'text-[var(--text-muted)]'
                    }`}
                  >
                    {card.trend_direction === 'up' && <ArrowUpRight className="h-3 w-3" />}
                    {card.trend_direction === 'down' && <ArrowDownRight className="h-3 w-3" />}
                    {card.trend_direction === 'neutral' && <Minus className="h-3 w-3" />}
                    <span className="truncate max-w-[115px]" title={card.trend}>
                      {card.trend}
                    </span>
                  </span>
                )}
              </div>

              <div className="space-y-1">
                <p className="line-clamp-2 text-[11px] leading-snug text-[var(--text-muted)]">
                  {card.description}
                </p>
                <div className="flex items-center justify-between border-t border-[var(--border-subtle)] pt-1 text-[10px] text-[var(--text-muted)]">
                  <span className="font-mono-data">
                    {card.last_updated
                      ? new Date(card.last_updated).toLocaleTimeString()
                      : 'No timestamp'}
                  </span>
                  {clickable && (
                    <span className="text-sky-600 dark:text-cyan-400 group-hover:underline">Inspect →</span>
                  )}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
};
