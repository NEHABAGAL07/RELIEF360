import React, { useMemo, useState } from 'react';
import { Bell, Crosshair, RefreshCw } from 'lucide-react';
import type { CriticalIntelligenceResponse, IntelligenceItem } from '../../types/relief360';
import { EmptyOrUnavailableState, SeverityBadge } from '../StatusBadges';

interface CriticalIntelligencePanelProps {
  intelligence: CriticalIntelligenceResponse | null;
  loading: boolean;
  error: string | null;
  onFocusItem: (item: IntelligenceItem) => void;
  onRefresh: () => void;
}

const CATEGORY_OPTIONS = [
  { id: 'all', label: 'All Signals' },
  { id: 'highest_priority', label: 'Settlement Priorities' },
  { id: 'critical_district', label: 'Critical Districts' },
  { id: 'high_risk_area', label: 'High Risk Areas' },
  { id: 'escalating_severity', label: 'Escalating Severity' },
  { id: 'attention_required', label: 'Alerts & Reports' },
];

const EPISTEMIC_LABEL_MAP: Record<string, string> = {
  verified_observation: 'Verified Observation',
  model_prediction: 'Model Estimate',
  rule_based_recommendation: 'Rule-Based Priority',
  unverified_report: 'Unverified Field Report',
  unavailable: 'Unavailable',
};

export const CriticalIntelligencePanel: React.FC<CriticalIntelligencePanelProps> = ({
  intelligence,
  loading,
  error,
  onFocusItem,
  onRefresh,
}) => {
  const [categoryFilter, setCategoryFilter] = useState('all');

  const items = useMemo(() => {
    const raw = intelligence?.items || [];
    const filtered =
      categoryFilter === 'all' ? raw : raw.filter((i) => i.category === categoryFilter);

    // Deduplicate identical consecutive alert items returned by backend feeds
    const deduped: IntelligenceItem[] = [];
    for (const item of filtered) {
      const prev = deduped[deduped.length - 1];
      if (
        prev &&
        prev.title.trim().toLowerCase() === item.title.trim().toLowerCase() &&
        prev.location.trim().toLowerCase() === item.location.trim().toLowerCase() &&
        prev.severity.toLowerCase() === item.severity.toLowerCase() &&
        prev.reason.trim().toLowerCase() === item.reason.trim().toLowerCase()
      ) {
        continue;
      }
      deduped.push(item);
    }
    return deduped;
  }, [intelligence, categoryFilter]);

  return (
    <section
      aria-label="Critical Intelligence Panel"
      className="r360-panel flex h-full flex-col overflow-hidden rounded-xl"
    >
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-4 py-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <Bell className="h-4 w-4 shrink-0 text-[var(--accent-action)]" />
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold text-[var(--text-primary)]">
              Immediate Attention
            </h2>
            <p className="truncate text-[11px] text-[var(--text-muted)]">
              Priority alerts &amp; locations · click to focus
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <select
            aria-label="Filter signals by type"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="r360-input rounded-md px-2 py-1 text-[11px]"
          >
            {CATEGORY_OPTIONS.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={onRefresh}
            title="Refresh intelligence panel"
            aria-label="Refresh critical intelligence"
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-2.5 overflow-y-auto p-3 text-xs">
        {error && (
          <div className="p-1">
            <EmptyOrUnavailableState
              title="Intelligence Feed Error"
              description={error}
              tone="error"
            />
          </div>
        )}

        {!error && loading && !intelligence && (
          <div className="space-y-2.5">
            {Array.from({ length: 3 }).map((_, idx) => (
              <div key={idx} className="r360-skeleton h-20 rounded-lg" />
            ))}
          </div>
        )}

        {!error && !loading && items.length === 0 && (
          <div className="p-1">
            <EmptyOrUnavailableState
              title="No Critical Signals"
              description="No active priority alerts or risk items match the current filter."
            />
          </div>
        )}

        {items.map((item) => {
          const epistemicText =
            EPISTEMIC_LABEL_MAP[item.epistemic_class] || item.epistemic_class;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onFocusItem(item)}
              className="group flex w-full flex-col gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 px-3.5 py-3 text-left transition-colors hover:border-[var(--accent-primary)] hover:bg-[var(--bg-hover)]"
            >
              {/* Minimal badges: Severity + Score only */}
              <div className="flex items-center justify-between gap-2">
                <SeverityBadge severity={item.severity} />
                {item.risk_score !== null && item.risk_score !== undefined && (
                  <span className="rounded bg-[var(--bg-muted)] px-1.5 py-0.5 font-mono-data text-[10px] font-semibold text-[var(--accent-action)]">
                    Score {item.risk_score}
                  </span>
                )}
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-semibold text-[var(--text-primary)] leading-snug">
                  {item.title}
                </span>
                <Crosshair className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)] group-hover:text-[var(--accent-text)]" />
              </div>

              <p className="line-clamp-2 text-[11px] leading-relaxed text-[var(--text-secondary)]">
                {item.reason}
              </p>

              <div className="flex items-center justify-between gap-2 pt-0.5 text-[10px] text-[var(--text-muted)]">
                <span className="truncate">{item.location}</span>
                <span className="shrink-0">{epistemicText}</span>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
};
