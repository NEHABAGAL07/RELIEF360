import React from 'react';
import { Info, ShieldAlert, X } from 'lucide-react';
import type { FeatureDetail } from '../types/relief360';
import { ProvenanceBadge } from './StatusBadges';

interface FeatureDetailPanelProps {
  feature: FeatureDetail | null;
  loading: boolean;
  onClose: () => void;
}

export const FeatureDetailPanel: React.FC<FeatureDetailPanelProps> = ({
  feature,
  loading,
  onClose,
}) => {
  if (!feature && !loading) return null;

  return (
    <aside
      aria-label="Feature details"
      className="r360-drawer-enter flex h-full w-full flex-col border-l border-[var(--border-subtle)] bg-[var(--bg-panel)] text-xs text-[var(--text-secondary)]"
    >
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <Info className="h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
          <span className="truncate text-[11px] font-semibold uppercase tracking-wider text-[var(--text-primary)]">
            {loading ? 'Loading feature...' : feature?.name || 'Feature Detail'}
          </span>
        </div>
        <button
          onClick={onClose}
          className="rounded-md p-1 text-[var(--text-muted)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          title="Close detail panel"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {loading ? (
        <div className="space-y-2.5 p-3.5">
          <div className="r360-skeleton h-5 w-2/3 rounded" />
          <div className="r360-skeleton h-20 rounded" />
          <div className="r360-skeleton h-24 rounded" />
        </div>
      ) : feature ? (
        <div className="flex-1 space-y-3.5 overflow-y-auto p-3.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <ProvenanceBadge
              isDemo={feature.is_demo}
              dataRole={feature.data_role}
            />
            <span className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 font-mono-data text-[10px] text-[var(--text-muted)]">
              {feature.feature_type}
            </span>
          </div>

          <section className="r360-surface rounded-lg p-3">
            <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              Attributes
            </div>
            <dl className="grid grid-cols-2 gap-x-2 gap-y-1.5">
              {Object.entries(feature.properties || {}).map(([k, v]) => (
                <React.Fragment key={k}>
                  <dt className="truncate text-[var(--text-muted)]">{k.replace(/_/g, ' ')}</dt>
                  <dd className="break-words text-right font-mono-data text-[var(--text-primary)]">
                    {v === null || v === undefined ? 'Unavailable' : String(v)}
                  </dd>
                </React.Fragment>
              ))}
            </dl>
          </section>

          <section className="r360-surface rounded-lg p-3">
            <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              Data Provenance
            </div>
            <dl className="space-y-1 text-[11px]">
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Source</dt>
                <dd className="text-right font-medium text-[var(--text-primary)]">
                  {feature.source_data || 'Unavailable'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Observation / Sync</dt>
                <dd className="text-right font-mono-data text-[var(--text-secondary)]">
                  {feature.timestamp || 'Not recorded'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Confidence</dt>
                <dd className="text-right font-mono-data text-[var(--text-secondary)]">
                  {feature.confidence !== null && feature.confidence !== undefined
                    ? `${Math.round(feature.confidence * 100)}%`
                    : 'Not scored'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Data Role</dt>
                <dd className="text-right text-[var(--text-secondary)]">
                  {feature.data_role || 'Standard geospatial lookup'}
                </dd>
              </div>
            </dl>
          </section>

          {feature.limitations && (
            <section className="rounded-lg border border-amber-300 bg-amber-50/80 p-3 dark:border-amber-500/35 dark:bg-amber-950/25">
              <div className="mb-1.5 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-amber-800 dark:text-amber-300">
                <ShieldAlert className="h-3.5 w-3.5" /> Limitations &amp; Caveats
              </div>
              <p className="text-[11px] leading-relaxed text-amber-900 dark:text-amber-200/90">
                {feature.limitations}
              </p>
            </section>
          )}
        </div>
      ) : null}
    </aside>
  );
};
