import React, { useState } from 'react';
import { CheckCircle2, Copy, Download, FileText, RefreshCw, ShieldAlert } from 'lucide-react';
import type { SituationReportResponse } from '../../types/relief360';
import { EmptyOrUnavailableState, EpistemicBadge, ProvenanceBadge, SeverityBadge } from '../StatusBadges';

interface SituationReportPanelProps {
  report: SituationReportResponse | null;
  loading: boolean;
  generating: boolean;
  error: string | null;
  onGenerate: () => void;
  onMarkReviewed: (reportId: string, reviewer: string) => void;
}

export const SituationReportPanel: React.FC<SituationReportPanelProps> = ({
  report,
  loading,
  generating,
  error,
  onGenerate,
  onMarkReviewed,
}) => {
  const [reviewerName, setReviewerName] = useState('Nodal Officer');
  const [copied, setCopied] = useState(false);

  const handleCopyMarkdown = async () => {
    if (!report) return;
    const text = [
      `# ${report.title}`,
      `Status: ${report.report_status} | Generated: ${new Date(report.generated_at).toISOString()}`,
      `Mode: ${report.generation_mode}`,
      '',
      '## Executive Summary',
      report.narrative_summary,
      '',
      '## Resource Gaps',
      ...report.sections.operational_resource_gaps.map((g) => `- ${g}`),
      '',
      '## Recommended Priorities',
      ...report.sections.recommended_priorities.map(
        (p) => `- ${p.title} (${p.location}): ${p.suggested_action} [${p.epistemic_class}]`
      ),
    ].join('\n');
    try {
      await navigator.clipboard?.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Ignore clipboard failure in headless contexts
    }
  };

  const handleDownloadJson = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `resqx-situation-report-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section
      aria-label="AI Situation Report"
      className="rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] backdrop-blur-sm overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-3 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <FileText className="h-4 w-4 text-sky-600 dark:text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
            AI Situation Report
          </h2>
          {report && (
            <>
              <span className="rounded border border-sky-300 dark:border-cyan-500/40 bg-sky-50 dark:bg-cyan-500/10 px-1.5 py-0.5 font-mono-data text-[10px] text-sky-800 dark:text-cyan-200">
                {report.report_status}
              </span>
              {report.is_demo && <ProvenanceBadge isDemo />}
              <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                {report.generation_mode}
              </span>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <button
            type="button"
            onClick={onGenerate}
            disabled={generating}
            className="flex items-center gap-1 rounded border border-sky-400 dark:border-cyan-500/50 bg-sky-50 dark:bg-cyan-500/15 px-2.5 py-1 text-[11px] font-medium text-sky-800 dark:text-cyan-200 hover:bg-sky-100 dark:hover:bg-cyan-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${generating ? 'animate-spin' : ''}`} />
            {generating ? 'Generating...' : 'Generate Verified SitRep'}
          </button>

          {report && (
            <>
              <button
                type="button"
                onClick={() => void handleCopyMarkdown()}
                className="flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-muted)] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]"
              >
                <Copy className="h-3 w-3" />
                {copied ? 'Copied' : 'Copy'}
              </button>
              <button
                type="button"
                onClick={handleDownloadJson}
                className="flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-muted)] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]"
              >
                <Download className="h-3 w-3" />
                Export JSON
              </button>
            </>
          )}
        </div>
      </div>

      <div className="p-3 text-xs space-y-3">
        {error && (
          <EmptyOrUnavailableState
            title="Situation Report Error"
            description={error}
            tone="error"
          />
        )}

        {!error && loading && !report && (
          <div className="text-[var(--text-muted)]">Synthesizing verified backend situation summary...</div>
        )}

        {!error && report && (
          <>
            <div className="rounded border border-sky-300 dark:border-cyan-500/30 bg-[var(--bg-surface)] p-3 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-semibold text-[var(--text-primary)]">{report.title}</div>
                <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                  Generated: {new Date(report.generated_at).toLocaleString()}
                </span>
              </div>
              <p className="text-xs leading-relaxed text-[var(--text-secondary)]">{report.narrative_summary}</p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-2.5">
              {/* Active Incidents */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-sky-700 dark:text-cyan-300">
                  Active Incidents ({report.sections.active_incidents.length})
                </div>
                {report.sections.active_incidents.length === 0 ? (
                  <div className="text-[11px] text-[var(--text-muted)]">No active incidents.</div>
                ) : (
                  <div className="space-y-1">
                    {report.sections.active_incidents.slice(0, 4).map((inc) => (
                      <div key={inc.id} className="rounded bg-[var(--bg-surface)] px-2 py-1 text-[11px]">
                        <div className="flex items-center justify-between gap-1">
                          <span className="truncate font-medium text-[var(--text-primary)]">{inc.name}</span>
                          <SeverityBadge severity={inc.severity} />
                        </div>
                        <div className="text-[10px] text-[var(--text-muted)]">{inc.location}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Highest-Risk Locations & Population */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-700 dark:text-amber-300">
                  Highest-Risk &amp; Population
                </div>
                <div className="rounded bg-[var(--bg-surface)] px-2 py-1.5 text-[11px]">
                  <span className="text-[var(--text-muted)]">Affected Pop.: </span>
                  <strong className="font-mono-data text-[var(--text-primary)]">
                    {report.sections.affected_population.display_value}
                  </strong>
                  <div className="text-[10px] text-[var(--text-muted)]">
                    {report.sections.affected_population.note}
                  </div>
                </div>
                {report.sections.highest_risk_locations.slice(0, 3).map((loc, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between gap-2 rounded bg-[var(--bg-surface)] px-2 py-1 text-[11px]"
                  >
                    <span className="truncate text-[var(--text-secondary)]">{loc.title}</span>
                    {loc.risk_score !== null && loc.risk_score !== undefined && (
                      <span className="font-mono-data text-amber-700 dark:text-amber-300">{loc.risk_score}</span>
                    )}
                  </div>
                ))}
              </div>

              {/* Critical Alerts & Rescue Ops */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
                  Rescue Ops &amp; Critical Alerts
                </div>
                <div className="grid grid-cols-2 gap-1 text-[10px]">
                  <div className="rounded bg-[var(--bg-surface)] px-2 py-1">
                    <span className="text-[var(--text-muted)]">Teams Deployed: </span>
                    <strong className="font-mono-data text-sky-700 dark:text-cyan-300">
                      {report.sections.rescue_operations.teams_deployed}/
                      {report.sections.rescue_operations.teams_total}
                    </strong>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] px-2 py-1">
                    <span className="text-[var(--text-muted)]">Pending Req: </span>
                    <strong className="font-mono-data text-amber-700 dark:text-amber-300">
                      {report.sections.rescue_operations.missions_pending}
                    </strong>
                  </div>
                </div>
                {report.sections.critical_alerts.length === 0 ? (
                  <div className="text-[11px] text-[var(--text-muted)]">
                    No external official alerts ingested; monitoring active incidents.
                  </div>
                ) : (
                  report.sections.critical_alerts.slice(0, 2).map((alt) => (
                    <div key={alt.id} className="rounded bg-[var(--bg-surface)] px-2 py-1 text-[11px]">
                      <div className="truncate text-[var(--text-primary)]">{alt.headline}</div>
                      <div className="text-[10px] text-[var(--text-muted)]">{alt.issuer}</div>
                    </div>
                  ))
                )}
              </div>

              {/* Resource Gaps & Recommended Priorities */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-red-700 dark:text-red-300">
                  Resource Gaps &amp; Priorities
                </div>
                <ul className="space-y-1 text-[11px] text-[var(--text-secondary)]">
                  {report.sections.operational_resource_gaps.slice(0, 2).map((gap, idx) => (
                    <li key={idx} className="rounded bg-[var(--bg-surface)] px-2 py-1 leading-snug">
                      {gap}
                    </li>
                  ))}
                </ul>
                {report.sections.recommended_priorities.slice(0, 2).map((pri, idx) => (
                  <div key={idx} className="rounded bg-[var(--bg-surface)] px-2 py-1 space-y-0.5 text-[10px]">
                    <div className="flex items-center justify-between gap-1">
                      <span className="truncate font-medium text-sky-800 dark:text-cyan-200">{pri.title}</span>
                      <EpistemicBadge epistemicClass={pri.epistemic_class} />
                    </div>
                    <div className="text-[var(--text-secondary)]">{pri.suggested_action}</div>
                  </div>
                ))}
              </div>
            </div>

            {/* Limitations & Human Review Workflow */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-subtle)] pt-2 text-[11px]">
              <div className="flex items-start gap-1.5 text-amber-900 dark:text-amber-200/90 max-w-3xl">
                <ShieldAlert className="h-3.5 w-3.5 shrink-0 mt-0.5 text-amber-600 dark:text-amber-400" />
                <span>{report.limitations.join(' ')}</span>
              </div>

              {report.id && report.report_status !== 'REVIEWED' && (
                <div className="flex items-center gap-1.5">
                  <input
                    type="text"
                    value={reviewerName}
                    onChange={(e) => setReviewerName(e.target.value)}
                    aria-label="Reviewer name"
                    className="w-32 rounded border border-[var(--border-subtle)] bg-[var(--bg-muted)] px-2 py-1 text-[11px] text-[var(--text-primary)]"
                  />
                  <button
                    type="button"
                    onClick={() => onMarkReviewed(report.id!, reviewerName)}
                    className="flex items-center gap-1 rounded border border-emerald-300 dark:border-emerald-500/40 bg-emerald-50 dark:bg-emerald-500/15 px-2.5 py-1 text-[11px] font-medium text-emerald-800 dark:text-emerald-200 hover:bg-emerald-100 dark:hover:bg-emerald-500/25"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Approve SitRep
                  </button>
                </div>
              )}

              {report.report_status === 'REVIEWED' && (
                <span className="flex items-center gap-1 text-emerald-700 dark:text-emerald-300 font-medium">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Reviewed by {report.reviewed_by || 'Officer'}
                </span>
              )}
            </div>
          </>
        )}
      </div>
    </section>
  );
};
