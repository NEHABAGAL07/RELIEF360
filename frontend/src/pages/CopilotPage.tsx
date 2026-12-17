import React, { useCallback, useEffect, useState } from 'react';
import { BookOpen, Bot, CheckCircle2, Info, Search, Send, ShieldAlert, Sparkles } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { ProvenanceBadge } from '../components/StatusBadges';
import type { CopilotResponse, CopilotStatusResponse } from '../types/relief360';

const SUGGESTED_QUESTIONS = [
  'Summarize the current disaster situation',
  'Which settlements are isolated?',
  'Which roads are currently inaccessible?',
  'Which areas have the highest verified exposure?',
  'Where should rescue resources be prioritized?',
  'What are the available alternate rescue routes?',
];

export const CopilotPage: React.FC = () => {
  const { activeIncident } = useIncident();
  const [status, setStatus] = useState<CopilotStatusResponse | null>(null);
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<Array<{ q: string; res: CopilotResponse }>>([]);

  const [kbQuery, setKbQuery] = useState('');
  const [kbDocs, setKbDocs] = useState<Array<Record<string, any>>>([]);
  const [kbChunks, setKbChunks] = useState<Array<Record<string, any>>>([]);
  const [kbLoading, setKbLoading] = useState(false);

  const loadKnowledge = useCallback(async (q?: string) => {
    setKbLoading(true);
    try {
      const res = await apiClient.listCopilotKnowledge(q?.trim() || undefined);
      if (Array.isArray(res.documents)) {
        setKbDocs(res.documents);
        setKbChunks([]);
      } else {
        setKbChunks(Array.isArray(res.matched_chunks) ? res.matched_chunks : []);
      }
    } catch {
      setKbDocs([]);
      setKbChunks([]);
    } finally {
      setKbLoading(false);
    }
  }, []);

  useEffect(() => {
    apiClient
      .getCopilotStatus()
      .then(setStatus)
      .catch(() => setStatus(null));
    void loadKnowledge();
  }, [loadKnowledge]);

  const submitQuestion = async (prompt: string) => {
    const trimmed = prompt.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.queryCopilot(trimmed, activeIncident?.id);
      setHistory((prev) => [{ q: trimmed, res }, ...prev]);
      setQuestion('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to query Copilot.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-4 py-2.5 text-xs">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-[var(--accent-primary)]" />
          <h1 className="text-sm font-semibold text-[var(--text-primary)]">
            RELIEF360 Operational Copilot
          </h1>
          {activeIncident && (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          )}
        </div>
        <div className="flex items-center gap-2 text-[11px]">
          <span className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-data text-[var(--text-secondary)]">
            LLM: {status?.configured ? `${status.provider}${status.model ? ` (${status.model})` : ''}` : 'Deterministic Grounding'}
          </span>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-hidden lg:grid-cols-12">
        {/* Main Query & Grounded Answers */}
        <div className="flex min-h-0 flex-col lg:col-span-8 border-r border-[var(--border-subtle)]">
          <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 space-y-2.5">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void submitQuestion(question);
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={
                  activeIncident
                    ? `Ask grounded operational questions about ${activeIncident.name}...`
                    : 'Ask an operational question across active disasters...'
                }
                aria-label="Copilot question"
                className="r360-input flex-1 rounded-lg px-3 py-2 text-xs"
              />
              <button
                type="submit"
                disabled={loading || !question.trim()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-medium text-white transition-opacity hover:opacity-90 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                {loading ? 'Analyzing...' : 'Ask Copilot'}
              </button>
            </form>

            <div className="flex flex-wrap gap-1.5">
              {SUGGESTED_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={loading}
                  onClick={() => void submitQuestion(q)}
                  className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)] disabled:opacity-50"
                >
                  <Sparkles className="h-3 w-3 text-[var(--accent-primary)]" />
                  {q}
                </button>
              ))}
            </div>

            {error && (
              <div className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/40 dark:bg-red-950/30 dark:text-red-300">
                {error}
              </div>
            )}
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto p-4 text-xs">
            {loading && (
              <div className="r360-panel space-y-2 rounded-lg p-4">
                <div className="r360-skeleton h-4 w-1/3 rounded" />
                <div className="r360-skeleton h-16 rounded" />
              </div>
            )}

            {history.length === 0 && !loading ? (
              <div className="r360-panel rounded-lg p-5 text-center space-y-2">
                <Bot className="mx-auto h-7 w-7 text-[var(--accent-primary)]" />
                <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                  Evidence-Grounded Disaster Copilot
                </h2>
                <p className="mx-auto max-w-lg text-[var(--text-muted)] leading-relaxed">
                  Select a prompt above or enter a question to inspect verified exposure, isolated settlements, blocked routes, resource priorities, and disaster alerts directly from PostGIS and official feeds.
                </p>
              </div>
            ) : (
              history.map((item, idx) => (
                <article key={idx} className="r360-panel space-y-3 rounded-lg p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2">
                    <div className="font-semibold text-[var(--text-primary)]">
                      {item.q}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <ProvenanceBadge isDemo={item.res.is_demo} />
                      <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono-data text-[10px] text-[var(--text-muted)]">
                        {item.res.mode}
                      </span>
                    </div>
                  </div>

                  <p className="whitespace-pre-wrap leading-relaxed text-[var(--text-primary)]">
                    {item.res.answer}
                  </p>

                  {item.res.llm_error && (
                    <div className="rounded-md border border-amber-300 bg-amber-50/70 px-2.5 py-1.5 text-[11px] text-amber-800 dark:border-amber-500/35 dark:bg-amber-950/25 dark:text-amber-200">
                      LLM fallback note: {item.res.llm_error}
                    </div>
                  )}

                  <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
                    <div className="rounded-lg border border-emerald-300 bg-emerald-50/60 p-2.5 dark:border-emerald-500/30 dark:bg-emerald-950/20">
                      <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
                        <CheckCircle2 className="h-3 w-3" /> Verified Facts
                      </div>
                      {item.res.verified_facts.length === 0 ? (
                        <div className="text-[11px] text-[var(--text-muted)]">None returned</div>
                      ) : (
                        <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-secondary)]">
                          {item.res.verified_facts.map((f, i) => (
                            <li key={i}>{f}</li>
                          ))}
                        </ul>
                      )}
                    </div>

                    <div className="rounded-lg border border-sky-300 bg-sky-50/60 p-2.5 dark:border-sky-500/30 dark:bg-sky-950/20">
                      <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-sky-700 dark:text-sky-300">
                        <Info className="h-3 w-3" /> Model / GIS Estimates
                      </div>
                      {item.res.estimates.length === 0 ? (
                        <div className="text-[11px] text-[var(--text-muted)]">None returned</div>
                      ) : (
                        <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-secondary)]">
                          {item.res.estimates.map((e, i) => (
                            <li key={i}>{e}</li>
                          ))}
                        </ul>
                      )}
                    </div>

                    <div className="rounded-lg border border-amber-300 bg-amber-50/60 p-2.5 dark:border-amber-500/30 dark:bg-amber-950/20">
                      <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-amber-800 dark:text-amber-300">
                        <ShieldAlert className="h-3 w-3" /> Unavailable Data
                      </div>
                      {item.res.unavailable_information.length === 0 ? (
                        <div className="text-[11px] text-[var(--text-muted)]">No gaps flagged</div>
                      ) : (
                        <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-secondary)]">
                          {item.res.unavailable_information.map((u, i) => (
                            <li key={i}>{u}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>

                  {item.res.sources.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 border-t border-[var(--border-subtle)] pt-2 text-[10px] text-[var(--text-muted)]">
                      <span className="font-semibold uppercase tracking-wider">Sources:</span>
                      {item.res.sources.map((src, i) => (
                        <span
                          key={i}
                          className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5"
                        >
                          {src.name} ({src.type})
                        </span>
                      ))}
                    </div>
                  )}
                </article>
              ))
            )}
          </div>
        </div>

        {/* Right Sidebar: RAG Knowledge Base */}
        <aside className="flex min-h-0 flex-col bg-[var(--bg-canvas)] lg:col-span-4">
          <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] p-3 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
              <BookOpen className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
              <span>SOP &amp; Disaster Knowledge Base</span>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void loadKnowledge(kbQuery);
              }}
              className="flex gap-1.5"
            >
              <input
                type="text"
                value={kbQuery}
                onChange={(e) => setKbQuery(e.target.value)}
                placeholder="Search NDMA SOPs, flood protocols..."
                className="r360-input flex-1 rounded-md px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] hover:border-[var(--accent-primary)]"
                aria-label="Search knowledge base"
              >
                <Search className="h-3.5 w-3.5" />
              </button>
            </form>
          </div>

          <div className="flex-1 space-y-2 overflow-y-auto p-3 text-xs">
            {kbLoading ? (
              <div className="space-y-2">
                <div className="r360-skeleton h-16 rounded-lg" />
                <div className="r360-skeleton h-16 rounded-lg" />
              </div>
            ) : kbChunks.length > 0 ? (
              kbChunks.map((ch, idx) => (
                <div key={idx} className="r360-panel rounded-lg p-2.5 space-y-1">
                  <div className="font-semibold text-[var(--text-primary)]">
                    {String(ch.document_title || 'SOP Match')}
                  </div>
                  <div className="text-[10px] text-[var(--accent-primary)]">
                    {String(ch.source_organization || 'Official Reference')}
                  </div>
                  <p className="text-[11px] leading-relaxed text-[var(--text-secondary)]">
                    {String(ch.content || '')}
                  </p>
                </div>
              ))
            ) : kbDocs.length === 0 ? (
              <div className="r360-surface rounded-lg p-3 text-[11px] text-[var(--text-muted)]">
                No SOP documents indexed yet.
              </div>
            ) : (
              kbDocs.map((doc) => (
                <div key={String(doc.id)} className="r360-panel rounded-lg p-2.5 space-y-1">
                  <div className="font-medium text-[var(--text-primary)]">{String(doc.title)}</div>
                  <div className="flex items-center justify-between text-[10px] text-[var(--text-muted)]">
                    <span>{String(doc.source_organization)}</span>
                    <span className="uppercase">{String(doc.category || 'sop')}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </aside>
      </div>
    </div>
  );
};
