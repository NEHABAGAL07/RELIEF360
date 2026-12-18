import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, FileDown, FileText, Plus, X } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import { CollapsibleSection, ModuleHeader } from '../components/ui';
import type { ReportRecord } from '../types/relief360';

export const ReportsPage: React.FC = () => {
  const { activeIncident } = useIncident();
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [title, setTitle] = useState('');
  const [reportKind, setReportKind] = useState<'operational' | 'historical_reconstruction' | 'demo'>(
    'operational'
  );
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
      setCreateOpen(false);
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

  const payload = (selected?.content_json || {}) as Record<string, any>;
  const summaryStats = (payload.summary || payload.overall_situation || {}) as Record<string, any>;
  const topPairs = Object.entries(summaryStats).filter(
    ([, v]) => typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean'
  );
  const sectionsEntries = Object.entries(payload).filter(
    ([k, v]) => k !== 'summary' && k !== 'overall_situation' && v !== null && v !== undefined
  );

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-[var(--bg-canvas)]">
      <ModuleHeader
        title="Situation Reports & Briefs"
        description="Executive operational digests, verified review sign-off, and auditable PDF exports"
        icon={<FileText className="h-4 w-4" />}
        badge={
          activeIncident ? (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          ) : undefined
        }
        actions={
          <button
            type="button"
            disabled={!activeIncident || loading}
            onClick={() => setCreateOpen(true)}
            className="r360-btn-primary inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[11px] font-medium disabled:opacity-50"
          >
            <Plus className="h-3.5 w-3.5" />
            New Situation Brief
          </button>
        }
      />

      {!activeIncident ? (
        <div className="p-6">
          <EmptyOrUnavailableState
            title="No Incident Selected"
            description="Select an incident from the header to view, verify, or generate situation reports."
          />
        </div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
          {/* Brief Discovery List */}
          <aside className="w-full max-h-[36%] shrink-0 overflow-y-auto border-b border-[var(--border-subtle)] bg-[var(--bg-panel)]/40 p-4 space-y-2 lg:max-h-none lg:w-72 lg:border-b-0 lg:border-r text-xs">
            {notice && <div className="r360-badge-info rounded-lg p-2.5 text-[11px]">{notice}</div>}

            <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              Brief Library ({reports.length})
            </div>

            {reports.length === 0 ? (
              <div className="r360-surface rounded-lg p-3 text-[var(--text-muted)]">
                No briefs generated yet for this incident.
              </div>
            ) : (
              reports.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => setSelectedId(r.id)}
                  className={`w-full rounded-lg border p-3 text-left transition-colors ${
                    selected?.id === r.id
                      ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)]'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-panel)] hover:border-[var(--border-strong)]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-semibold text-[var(--text-primary)]">{r.title}</span>
                    <ProvenanceBadge isDemo={r.is_demo} />
                  </div>
                  <div className="mt-1 flex items-center justify-between font-mono-data text-[10px] text-[var(--text-muted)]">
                    <span className="uppercase">{r.report_status}</span>
                    <span>{new Date(r.generated_at).toLocaleDateString()}</span>
                  </div>
                </button>
              ))
            )}
          </aside>

          {/* Editorial Brief Reader */}
          <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8 text-xs">
            {!selected ? (
              <div className="mx-auto max-w-3xl">
                <EmptyOrUnavailableState
                  title="Select or Generate a Report"
                  description="Situation reports aggregate verified infrastructure exposure, road connectivity, missions, and official alerts."
                />
              </div>
            ) : (
              <article className="mx-auto max-w-4xl space-y-6">
                {/* Document Header */}
                <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border-subtle)] pb-5">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <ProvenanceBadge isDemo={selected.is_demo} />
                      <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2 py-0.5 font-mono-data text-[10px] uppercase text-[var(--text-secondary)]">
                        {selected.report_kind} · {selected.report_status}
                      </span>
                    </div>
                    <h2 className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
                      {selected.title}
                    </h2>
                    <div className="font-mono-data text-[11px] text-[var(--text-muted)]">
                      Generated {new Date(selected.generated_at).toLocaleString()}
                      {selected.reviewed_by ? ` · Verified by ${selected.reviewed_by}` : ''}
                    </div>
                  </div>

                  <a
                    href={apiClient.getReportPdfUrl(activeIncident.id, selected.id)}
                    target="_blank"
                    rel="noreferrer"
                    className="r360-btn-primary inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-medium"
                  >
                    <FileDown className="h-3.5 w-3.5" />
                    Export PDF
                  </a>
                </header>

                {selected.report_status !== 'reviewed' && (
                  <div className="r360-panel flex flex-wrap items-center gap-2 rounded-xl p-3">
                    <input
                      type="text"
                      value={reviewer}
                      onChange={(e) => setReviewer(e.target.value)}
                      placeholder="Reviewer name / role"
                      className="r360-input min-w-[160px] flex-1 rounded-md px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => void handleReview(selected.id)}
                      className="r360-btn-primary inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Approve &amp; Mark Reviewed
                    </button>
                  </div>
                )}

                {/* Readable Executive Metrics extracted from content_json */}
                {topPairs.length > 0 && (
                  <section className="space-y-2.5">
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      Operational Summary
                    </h3>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      {topPairs.slice(0, 8).map(([key, val]) => (
                        <div key={key} className="r360-panel rounded-xl p-3.5">
                          <div className="text-[10px] uppercase text-[var(--text-muted)]">
                            {key.replace(/_/g, ' ')}
                          </div>
                          <div className="mt-1 font-mono-data text-base font-semibold text-[var(--text-primary)]">
                            {val === null || val === undefined ? 'Unavailable' : String(val)}
                          </div>
                        </div>
                      ))}
                    </div>
                  </section>
                )}

                {/* Structured Document Sections */}
                {sectionsEntries.length > 0 && (
                  <section className="space-y-4">
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      Detailed Findings &amp; Telemetry
                    </h3>
                    <div className="space-y-3">
                      {sectionsEntries.map(([secKey, secVal]) => (
                        <div key={secKey} className="r360-panel rounded-xl p-4 space-y-2">
                          <h4 className="text-xs font-semibold capitalize text-[var(--text-primary)]">
                            {secKey.replace(/_/g, ' ')}
                          </h4>
                          {typeof secVal === 'string' || typeof secVal === 'number' || typeof secVal === 'boolean' ? (
                            <p className="leading-relaxed text-[var(--text-secondary)]">
                              {String(secVal)}
                            </p>
                          ) : Array.isArray(secVal) ? (
                            secVal.length === 0 ? (
                              <p className="text-[11px] text-[var(--text-muted)]">None recorded.</p>
                            ) : (
                              <ul className="list-disc space-y-1 pl-4 text-[var(--text-secondary)]">
                                {secVal.slice(0, 12).map((item, idx) => (
                                  <li key={idx}>
                                    {typeof item === 'object' && item !== null
                                      ? Object.entries(item as Record<string, unknown>)
                                          .slice(0, 4)
                                          .map(([k, v]) => `${k.replace(/_/g, ' ')}: ${String(v ?? 'N/A')}`)
                                          .join(' · ')
                                      : String(item)}
                                  </li>
                                ))}
                              </ul>
                            )
                          ) : (
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                              {Object.entries(secVal as Record<string, unknown>).map(([k, v]) => (
                                <div
                                  key={k}
                                  className="flex items-center justify-between rounded-md bg-[var(--bg-surface)] px-2.5 py-1.5"
                                >
                                  <span className="text-[11px] text-[var(--text-muted)]">
                                    {k.replace(/_/g, ' ')}
                                  </span>
                                  <span className="font-mono-data text-[11px] font-medium text-[var(--text-primary)]">
                                    {typeof v === 'object' ? JSON.stringify(v) : String(v ?? 'N/A')}
                                  </span>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </section>
                )}

                {/* Technical Audit Payload (Collapsed by default) */}
                <CollapsibleSection
                  title="Inspect Raw Audit JSON"
                  subtitle="Machine-readable structured snapshot for verification"
                  defaultOpen={false}
                >
                  <pre className="overflow-x-auto rounded-lg bg-[var(--bg-canvas)] p-3 font-mono-data text-[11px] leading-relaxed text-[var(--text-secondary)]">
                    {JSON.stringify(selected.content_json, null, 2)}
                  </pre>
                </CollapsibleSection>
              </article>
            )}
          </main>
        </div>
      )}

      {/* Generate Brief Modal */}
      {createOpen && activeIncident && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Generate Situation Brief"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
        >
          <form
            onSubmit={handleGenerate}
            className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Generate Situation Brief
              </h2>
              <button type="button" onClick={() => setCreateOpen(false)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>

            <div>
              <label className="mb-1 block text-[var(--text-secondary)]">Custom Title (optional)</label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., 1800 IST District Flood Brief"
                className="r360-input w-full rounded-md px-2.5 py-1.5"
              />
            </div>

            <div>
              <label className="mb-1 block text-[var(--text-secondary)]">Classification</label>
              <select
                aria-label="Report classification"
                value={reportKind}
                onChange={(e) =>
                  setReportKind(
                    e.target.value as 'operational' | 'historical_reconstruction' | 'demo'
                  )
                }
                className="r360-input w-full rounded-md px-2.5 py-1.5"
              >
                <option value="operational">Operational Brief</option>
                <option value="historical_reconstruction">Historical Reconstruction</option>
                <option value="demo">Demo Exercise Brief</option>
              </select>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={loading}
                className="r360-btn-primary rounded-md px-3.5 py-1.5 font-medium disabled:opacity-50"
              >
                Generate Report
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
