import React, { useMemo, useState } from 'react';
import { Bell, Crosshair, RefreshCw } from 'lucide-react';
import type { CriticalIntelligenceResponse, IntelligenceItem } from '../../types/relief360';
import {
  EmptyOrUnavailableState,
  EpistemicBadge,
  ProvenanceBadge,
  SeverityBadge,
} from '../StatusBadges';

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
    if (categoryFilter === 'all') return raw;
    return raw.filter((i) => i.category === categoryFilter);
  }, [intelligence, categoryFilter]);

  return (
    <section
      aria-label="Critical Intelligence Panel"
      className="r360-panel flex h-full flex-col overflow-hidden rounded-xl"
    >
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-4 py-3">
        <div className="flex items-center gap-2 min-w-0">
          <Bell className="h-4 w-4 shrink-0 text-[var(--accent-action)]" />
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold text-[var(--text-primary)]">
              Immediate Attention
            </h2>
            <p className="truncate text-[11px] text-[var(--text-muted)]">
              Critical alerts &amp; priority locations · click to focus
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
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

      <div className="flex-1 divide-y divide-[var(--border-subtle)] overflow-y-auto text-xs">
        {error && (
          <div className="p-4">
            <EmptyOrUnavailableState
              title="Intelligence Feed Error"
              description={error}
              tone="error"
            />
          </div>
        )}

        {!error && loading && !intelligence && (
          <div className="space-y-3 p-4">
            {Array.from({ length: 3 }).map((_, idx) => (
              <div key={idx} className="r360-skeleton h-16 rounded-lg" />
            ))}
          </div>
        )}

        {!error && !loading && items.length === 0 && (
          <div className="p-4">
            <EmptyOrUnavailableState
              title="No Critical Signals"
              description="No active priority alerts or risk items match the current filter."
            />
          </div>
        )}

        {items.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => onFocusItem(item)}
            className="group flex w-full flex-col gap-1.5 px-4 py-3 text-left transition-colors hover:bg-[var(--bg-hover)]"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <SeverityBadge severity={item.severity} />
                <EpistemicBadge epistemicClass={item.epistemic_class} />
                {item.is_demo && <ProvenanceBadge isDemo />}
              </div>
              {item.risk_score !== null && item.risk_score !== undefined && (
                <span className="font-mono-data text-[11px] font-semibold text-[var(--accent-action)]">
                  Score {item.risk_score}
                </span>
              )}
            </div>

            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-[var(--text-primary)] leading-snug">
                {item.title}
              </span>
              <Crosshair className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)] group-hover:text-[var(--accent-text)]" />
            </div>

            <p className="line-clamp-2 text-[11px] text-[var(--text-secondary)]">{item.reason}</p>

            <div className="flex items-center justify-between gap-2 text-[10px] text-[var(--text-muted)]">
              <span className="truncate">
                Next: <strong className="font-medium text-[var(--text-secondary)]">{item.suggested_action}</strong>
              </span>
              <span className="shrink-0 truncate">{item.location}</span>
            </div>
          </button>
        ))}
      </div>
    </section>
  );
};
