import React, { useMemo, useState } from 'react';
import { Brain, Crosshair, RefreshCw } from 'lucide-react';
import type { CriticalIntelligenceResponse, IntelligenceItem } from '../../types/relief360';
import {
  EmptyOrUnavailableState,
  EpistemicBadge,
  HazardBadge,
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

const CATEGORY_TABS = [
  { id: 'all', label: 'All' },
  { id: 'highest_priority', label: 'Priority' },
  { id: 'critical_district', label: 'Districts' },
  { id: 'high_risk_area', label: 'High Risk' },
  { id: 'escalating_severity', label: 'Escalating' },
  { id: 'attention_required', label: 'Alerts/Reports' },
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
      className="flex h-full flex-col rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] backdrop-blur-sm overflow-hidden"
    >
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3 py-2">
        <div className="flex items-center gap-2 min-w-0">
          <Brain className="h-4 w-4 shrink-0 text-sky-600 dark:text-cyan-400" />
          <div className="min-w-0">
            <h2 className="truncate text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
              Critical Intelligence
            </h2>
            <p className="truncate text-[10px] text-[var(--text-muted)]">
              Deterministic risk scoring · click item to focus map
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          title="Refresh intelligence panel"
          aria-label="Refresh critical intelligence"
          className="rounded border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* Epistemic Differentiation Summary Bar */}
      {intelligence && (
        <div className="flex flex-wrap items-center gap-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-[10px] text-[var(--text-secondary)]">
          <span className="text-emerald-700 dark:text-emerald-300">
            Verified: {intelligence.epistemic_counts.verified_observation ?? 0}
          </span>
          <span className="text-[var(--text-muted)]">·</span>
          <span className="text-blue-700 dark:text-blue-300">
            Model Est: {intelligence.epistemic_counts.model_prediction ?? 0}
          </span>
          <span className="text-[var(--text-muted)]">·</span>
          <span className="text-sky-700 dark:text-cyan-300">
            Rule Priority: {intelligence.epistemic_counts.rule_based_recommendation ?? 0}
          </span>
          <span className="text-[var(--text-muted)]">·</span>
          <span className="text-amber-700 dark:text-amber-300">
            Unverified: {intelligence.epistemic_counts.unverified_report ?? 0}
          </span>
        </div>
      )}

      {/* Category Filter Pills */}
      <div className="flex items-center gap-1 overflow-x-auto border-b border-[var(--border-subtle)] px-2.5 py-1.5">
        {CATEGORY_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setCategoryFilter(tab.id)}
            className={`shrink-0 rounded px-2 py-0.5 text-[10px] font-medium transition-colors ${
              categoryFilter === tab.id
                ? 'bg-sky-100 dark:bg-cyan-500/20 text-sky-800 dark:text-cyan-200 border border-sky-300 dark:border-cyan-500/40'
                : 'text-[var(--text-muted)] hover:bg-[var(--bg-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-2.5 space-y-2 text-xs">
        {error && (
          <EmptyOrUnavailableState
            title="Intelligence Feed Error"
            description={error}
            tone="error"
          />
        )}

        {!error && loading && !intelligence && (
          <div className="text-[var(--text-muted)] p-2">Computing deterministic risk priorities...</div>
        )}

        {!error && !loading && items.length === 0 && (
          <EmptyOrUnavailableState
            title="No Intelligence Signals"
            description="No active priority alerts or risk items match the selected category."
          />
        )}

        {items.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => onFocusItem(item)}
            className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 text-left transition-colors hover:border-[var(--accent-primary)] hover:bg-[var(--bg-hover)] space-y-1.5"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1">
                <SeverityBadge severity={item.severity} />
                <HazardBadge hazard={item.disaster_type} />
                <EpistemicBadge epistemicClass={item.epistemic_class} />
                {item.is_demo && <ProvenanceBadge isDemo />}
              </div>
              {item.risk_score !== null && item.risk_score !== undefined && (
                <span className="shrink-0 rounded bg-[var(--bg-canvas)] px-1.5 py-0.5 font-mono-data text-[11px] font-bold text-amber-700 dark:text-amber-300">
                  {item.risk_score}
                </span>
              )}
            </div>

            <div className="flex items-center justify-between gap-2">
              <div className="font-semibold text-[var(--text-primary)] leading-snug">{item.title}</div>
              <Crosshair className="h-3.5 w-3.5 shrink-0 text-sky-600 dark:text-cyan-400" />
            </div>

            <div className="text-[11px] text-[var(--text-secondary)]">{item.reason}</div>

            <div className="rounded bg-[var(--bg-surface)] px-2 py-1 text-[10px] text-sky-800 dark:text-cyan-200">
              <strong className="text-sky-600 dark:text-cyan-400">Action:</strong> {item.suggested_action}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-[var(--text-muted)]">
              <span className="truncate">{item.location} · {item.data_source}</span>
              <span className="font-mono-data">
                {item.last_updated ? new Date(item.last_updated).toLocaleTimeString() : 'N/A'}
              </span>
            </div>
          </button>
        ))}
      </div>
    </section>
  );
};
