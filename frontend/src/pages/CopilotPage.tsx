import React, { useCallback, useEffect, useState } from 'react';
import { BookOpen, Search } from 'lucide-react';
import { apiClient } from '../api/client';
import { CopilotAssistantPanel } from '../components/copilot/CopilotAssistantPanel';

export const CopilotPage: React.FC = () => {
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
    void loadKnowledge();
  }, [loadKnowledge]);

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-hidden lg:grid-cols-12">
        {/* Main Streaming Sarthi Disaster Intelligence Panel */}
        <div className="flex min-h-0 flex-col lg:col-span-8 border-r border-[var(--border-subtle)]">
          <CopilotAssistantPanel variant="page" />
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
