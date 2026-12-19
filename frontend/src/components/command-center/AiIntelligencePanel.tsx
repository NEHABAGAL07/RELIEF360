import React from 'react';
import { Bot, CheckCircle2, Crosshair, FileText, RefreshCw, Satellite, Sparkles } from 'lucide-react';
import type {
  CriticalIntelligenceResponse,
  IntelligenceItem,
  SatelliteObservationSummary,
  SituationReportResponse,
} from '../../types/relief360';
import { EmptyOrUnavailableState, EpistemicBadge, ProvenanceBadge, SeverityBadge } from '../StatusBadges';

interface AiIntelligencePanelProps {
  intelligence: CriticalIntelligenceResponse | null;
  intelLoading: boolean;
  intelError: string | null;
  situationReport: SituationReportResponse | null;
  reportLoading: boolean;
  reportGenerating: boolean;
  satelliteSummary?: SatelliteObservationSummary | null;
  onFocusItem: (item: IntelligenceItem) => void;
  onRefreshIntel: () => void;
  onGenerateSitRep: () => void;
  onOpenFullReport: () => void;
  onApproveSitRep?: (reportId: string, reviewer: string) => void;
}

export const AiIntelligencePanel: React.FC<AiIntelligencePanelProps> = ({
  intelligence,
  intelLoading,
  intelError,
  situationReport,
  reportLoading,
  reportGenerating,
  satelliteSummary,
  onFocusItem,
  onRefreshIntel,
  onGenerateSitRep,
  onOpenFullReport,
  onApproveSitRep,
}) => {
  const priorityItems = (intelligence?.items || []).slice(0, 4);
  const resourceGaps = situationReport?.sections?.operational_resource_gaps?.slice(0, 2) || [];

  return (
    <section
      aria-label="AI Intelligence Panel"
      className="r360-panel flex flex-col overflow-hidden rounded-xl"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <Sparkles className="h-4 w-4 shrink-0 text-[#24563B] dark:text-[#A5AAA6]" />
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold text-[var(--text-primary)]">
              AI Risk &amp; Early Warning Intelligence
            </h2>
            <p className="truncate text-[11px] text-[var(--text-muted)]">
              Flood detection, critical area scoring, and response priorities
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={reportGenerating}
            onClick={onGenerateSitRep}
            className="r360-btn-primary inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium disabled:opacity-50"
          >
            <Bot className="h-3 w-3" />
            <span>{reportGenerating ? 'Generating...' : 'Refresh SitRep'}</span>
          </button>
          <button
            type="button"
            onClick={onOpenFullReport}
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]"
          >
            <FileText className="h-3 w-3" />
            <span>Full Brief</span>
          </button>
          <button
            type="button"
            onClick={onRefreshIntel}
            aria-label="Refresh AI intelligence"
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${intelLoading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      <div className="space-y-3.5 p-4 text-xs">
        {/* Executive Situation Assessment & Flood / Satellite Status */}
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Situation Synthesis
              </span>
              {situationReport && (
                <>
                  <span className="r360-badge-info rounded px-1.5 py-0.5 font-mono-data text-[10px]">
                    {situationReport.report_status}
                  </span>
                  {situationReport.is_demo && <ProvenanceBadge isDemo />}
                </>
              )}
            </div>
            {situationReport?.id &&
              situationReport.report_status !== 'REVIEWED' &&
              onApproveSitRep && (
                <button
                  type="button"
                  onClick={() => onApproveSitRep(situationReport.id!, 'Nodal Officer')}
                  className="inline-flex items-center gap-1 rounded border border-[#24563B] px-2 py-0.5 text-[10px] font-medium text-[var(--accent-text)] hover:bg-[var(--accent-surface)]"
                >
                  <CheckCircle2 className="h-3 w-3" />
                  <span>Approve</span>
                </button>
              )}
          </div>

          {reportLoading && !situationReport ? (
            <div className="r360-skeleton h-12 rounded" />
          ) : situationReport ? (
            <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
              {situationReport.narrative_summary}
            </p>
          ) : (
            <p className="text-[11px] text-[var(--text-muted)]">
              No automated situation synthesis generated for the active scope yet.
            </p>
          )}

          {satelliteSummary && (
            <div className="flex items-center gap-2 border-t border-[var(--border-subtle)] pt-2 text-[11px] text-[var(--text-muted)]">
              <Satellite className="h-3.5 w-3.5 shrink-0 text-[var(--accent-text)]" />
              <span className="truncate">{satelliteSummary.notice}</span>
            </div>
          )}

          {resourceGaps.length > 0 && (
            <div className="space-y-1 border-t border-[var(--border-subtle)] pt-2">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--status-high-text)]">
                Identified Bottlenecks
              </div>
              {resourceGaps.map((gap, idx) => (
                <div key={idx} className="text-[11px] text-[var(--text-secondary)]">
                  • {gap}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Prioritized Critical Areas & Suggested Actions */}
        {intelError ? (
          <EmptyOrUnavailableState
            title="AI Risk Scoring Unavailable"
            description={intelError}
            tone="error"
          />
        ) : priorityItems.length === 0 && !intelLoading ? (
          <EmptyOrUnavailableState
            title="No Elevated AI Risk Priorities"
            description="No critical districts, flood risk escalations, or isolated settlements flagged right now."
          />
        ) : (
          <div className="space-y-2">
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              <span>Critical Areas &amp; Suggested Priorities</span>
              <span>Click to focus map</span>
            </div>
            <div className="divide-y divide-[var(--border-subtle)] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
              {priorityItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onFocusItem(item)}
                  className="group flex w-full flex-col gap-1 px-3 py-2.5 text-left transition-colors hover:bg-[var(--bg-hover)]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <SeverityBadge severity={item.severity} />
                      <EpistemicBadge epistemicClass={item.epistemic_class} />
                    </div>
                    <div className="flex items-center gap-1.5">
                      {item.risk_score !== null && item.risk_score !== undefined && (
                        <span className="font-mono-data text-[10px] font-semibold text-[var(--text-primary)]">
                          Risk {item.risk_score}
                        </span>
                      )}
                      <Crosshair className="h-3.5 w-3.5 text-[var(--text-muted)] group-hover:text-[var(--accent-text)]" />
                    </div>
                  </div>
                  <div className="font-semibold text-[var(--text-primary)]">{item.title}</div>
                  <div className="flex items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
                    <span className="truncate">
                      Priority: <strong className="font-medium text-[var(--text-secondary)]">{item.suggested_action}</strong>
                    </span>
                    <span className="shrink-0 truncate">{item.location}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
};

