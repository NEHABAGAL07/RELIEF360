import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, FileDown, FileText, Plus } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import type { ReportRecord } from '../types/relief360';

export const ReportsPage: React.FC = () => {
  const { activeIncident } = useIncident();
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [title, setTitle] = useState('');
  const [reportKind, setReportKind] = useState<'operational' | 'historical_reconstruction' | 'demo'>('operational');
  const [reviewer, setReviewer] = useState('State EOC Duty Officer');
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const incidentId = activeIncident?.id;
  const loadReports = useCallback(async () => {
    if (!incidentId) {
      setReports([]);
      return;
    }
    setLoading(true);
    try {
      const list = (await apiClient.listReports(incidentId)) as unknown as ReportRecord[];
      const safeList = list || [];
      setReports(safeList);
      setSelectedId((prev) =>
        prev && safeList.some((r) => r.id === prev) ? prev : safeList[0]?.id ?? null
      );
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to load situation reports.');
    } finally {
      setLoading(false);
    }
  }, [incidentId]);

  useEffect(() => {
    void loadReports();
  }, [loadReports]);

  const selected = reports.find((r) => r.id === selectedId) || reports[0] || null;

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeIncident) return;
    setLoading(true);
    setNotice(null);
    try {
      const created = (await apiClient.generateReport(activeIncident.id, {
        title: title.trim() || undefined,
        report_kind: activeIncident.is_demo ? 'demo' : reportKind,
      })) as unknown as ReportRecord;
      setTitle('');
      await loadReports();
      if (created?.id) setSelectedId(created.id);
      setNotice('Situation report generated from live PostGIS & operational tables.');
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Report generation failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleReview = async (reportId: string) => {
    if (!activeIncident || !reviewer.trim()) return;
    setLoading(true);
    try {
      await apiClient.reviewReport(activeIncident.id, reportId, reviewer.trim());
      await loadReports();
      setNotice(`Report marked reviewed by ${reviewer.trim()}.`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Review update failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-4 py-2.5 text-xs">
        <div className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-[var(--accent-primary)]" />
          <h1 className="text-sm font-semibold text-[var(--text-primary)]">
            Situation Reports &amp; Operational Briefs
          </h1>
          {activeIncident && (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          )}
        </div>
      </div>

      {!activeIncident ? (
        <div className="p-4">
          <EmptyOrUnavailableState
            title="No Incident Selected"
            description="Select an incident from the header to generate, review, or export situation reports."
          />
        </div>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-1 overflow-y-auto lg:grid-cols-12 lg:overflow-hidden">
          <aside className="flex flex-col border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 space-y-3 lg:overflow-y-auto lg:border-b-0 lg:border-r lg:col-span-4 text-xs">
            <form onSubmit={handleGenerate} className="r360-panel rounded-lg p-3 space-y-2">
              <div className="font-semibold text-[var(--text-primary)]">
                Generate Situation Report
              </div>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Optional custom report title..."
                className="r360-input w-full rounded-md px-2.5 py-1.5 text-xs"
              />
              <select
                aria-label="Report classification"
                value={reportKind}
                onChange={(e) =>
                  setReportKind(
                    e.target.value as 'operational' | 'historical_reconstruction' | 'demo'
                  )
                }
                className="r360-input w-full rounded-md px-2.5 py-1.5 text-xs"
              >
                <option value="operational">Operational Brief</option>
                <option value="historical_reconstruction">Historical Reconstruction</option>
                <option value="demo">Demo Exercise Brief</option>
              </select>
              <button
                type="submit"
                disabled={loading}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-md bg-[var(--accent-primary)] px-3 py-1.5 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
                Generate Situation Report
              </button>
            </form>

            {notice && (
              <div className="rounded-lg border border-sky-300 bg-sky-50 px-3 py-2 text-[11px] text-[var(--text-primary)] dark:border-cyan-500/40 dark:bg-cyan-950/30">
                {notice}
              </div>
            )}

            <div className="space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Generated Briefs ({reports.length})
              </div>
              {reports.length === 0 ? (
                <div className="r360-surface rounded-lg p-3 text-[var(--text-muted)]">
                  No reports generated yet for this incident.
                </div>
              ) : (
                reports.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => setSelectedId(r.id)}
                    className={`w-full rounded-lg border p-2.5 text-left transition-colors ${
                      selected?.id === r.id
                        ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)]'
                        : 'border-[var(--border-subtle)] bg-[var(--bg-panel)] hover:border-[var(--border-strong)]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-semibold text-[var(--text-primary)]">
                        {r.title}
                      </span>
                      <ProvenanceBadge isDemo={r.is_demo} />
                    </div>
                    <div className="mt-1 flex items-center justify-between font-mono-data text-[10px] text-[var(--text-muted)]">
                      <span className="uppercase">{r.report_status}</span>
                      <span>{new Date(r.generated_at).toLocaleDateString()}</span>
                    </div>
                  </button>
                ))
              )}
            </div>
          </aside>

          <section className="flex-1 p-3 sm:p-4 lg:overflow-y-auto lg:col-span-8 text-xs">
            {!selected ? (
              <EmptyOrUnavailableState
                title="Select or Generate a Report"
                description="Situation reports aggregate verified infrastructure exposure, road connectivity, missions, and official alerts."
              />
            ) : (
              <div className="r360-panel mx-auto max-w-4xl space-y-4 rounded-lg p-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] pb-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <ProvenanceBadge isDemo={selected.is_demo} />
                      <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 font-mono-data text-[10px] uppercase text-[var(--text-secondary)]">
                        {selected.report_kind} · {selected.report_status}
                      </span>
                    </div>
                    <h2 className="mt-1.5 text-base font-semibold text-[var(--text-primary)]">
                      {selected.title}
                    </h2>
                    <div className="mt-0.5 font-mono-data text-[11px] text-[var(--text-muted)]">
                      Generated {new Date(selected.generated_at).toLocaleString()}
                      {selected.reviewed_by ? ` · Reviewed by ${selected.reviewed_by}` : ''}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <a
                      href={apiClient.getReportPdfUrl(activeIncident.id, selected.id)}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)]"
                    >
                      <FileDown className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                      Export PDF
                    </a>
                  </div>
                </div>

                {selected.report_status !== 'reviewed' && (
                  <div className="r360-surface flex flex-wrap items-center gap-2 rounded-lg p-2.5">
                    <input
                      type="text"
                      value={reviewer}
                      onChange={(e) => setReviewer(e.target.value)}
                      placeholder="Reviewer name / role"
                      className="r360-input min-w-[140px] flex-1 rounded-md px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => void handleReview(selected.id)}
                      className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Approve &amp; Mark Reviewed
                    </button>
                  </div>
                )}

                <pre className="overflow-x-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 font-mono-data text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  {JSON.stringify(selected.content_json, null, 2)}
                </pre>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
};
