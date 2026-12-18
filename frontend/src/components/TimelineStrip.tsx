import React, { useEffect, useState } from 'react';
import { Bell, ChevronDown, ChevronUp, Clock, Cpu, Flag, Radio, Satellite } from 'lucide-react';
import { apiClient } from '../api/client';
import type { TimelineEvent } from '../types/relief360';
import { ProvenanceBadge } from './StatusBadges';

interface TimelineStripProps {
  incidentId?: string;
}

export const TimelineStrip: React.FC<TimelineStripProps> = ({ incidentId }) => {
  const [expanded, setExpanded] = useState(false);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!incidentId) {
      setEvents([]);
      return;
    }
    let cancelled = false;
    setLoading(true);
    apiClient
      .getTimeline(incidentId)
      .then((res) => {
        if (!cancelled) setEvents(Array.isArray(res) ? res : []);
      })
      .catch(() => {
        if (!cancelled) setEvents([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [incidentId]);

  const iconFor = (kind: TimelineEvent['kind']) => {
    switch (kind) {
      case 'scene':
        return <Satellite className="h-3.5 w-3.5 text-cyan-600 dark:text-cyan-400" />;
      case 'job':
        return <Cpu className="h-3.5 w-3.5 text-blue-600 dark:text-blue-400" />;
      case 'field_report':
        return <Radio className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />;
      case 'alert':
        return <Bell className="h-3.5 w-3.5 text-red-600 dark:text-red-400" />;
      case 'audit':
        return <Flag className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />;
      default:
        return <Clock className="h-3.5 w-3.5 text-[var(--text-muted)]" />;
    }
  };

  return (
    <div className="border-t border-[var(--border-subtle)] bg-[var(--bg-shell)] text-xs transition-colors">
      <div className="flex items-center justify-between px-3.5 py-2">
        <button
          onClick={() => setExpanded((v) => !v)}
          className="flex items-center gap-2 text-left text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)]"
        >
          <Clock className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          <span className="font-semibold uppercase tracking-wider text-[11px]">
            Incident Timeline &amp; Satellite Passes
          </span>
          <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
            {loading ? 'Loading...' : `${events.length} events`}
          </span>
          {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronUp className="h-3.5 w-3.5" />}
        </button>

        {events.length > 0 && !expanded && (
          <div className="hidden items-center gap-3 overflow-x-auto sm:flex">
            {events.slice(-4).map((ev) => (
              <div key={ev.id} className="flex items-center gap-1.5 whitespace-nowrap text-[11px]">
                {iconFor(ev.kind)}
                <span className="text-[var(--text-primary)]">{ev.title}</span>
                <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                  {new Date(ev.timestamp).toLocaleDateString()}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {expanded && (
        <div className="max-h-52 overflow-y-auto border-t border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3.5 py-2.5">
          {events.length === 0 ? (
            <div className="text-[var(--text-muted)]">
              No recorded satellite passes, analyses, or operational updates for this incident.
            </div>
          ) : (
            <div className="space-y-2">
              {events.map((ev) => (
                <div
                  key={ev.id}
                  className="r360-panel flex flex-col gap-2 rounded-lg px-3 py-2 sm:flex-row sm:items-start sm:justify-between sm:gap-3"
                >
                  <div className="flex items-start gap-2.5">
                    <div className="mt-0.5">{iconFor(ev.kind)}</div>
                    <div>
                      <div className="font-medium text-[var(--text-primary)]">{ev.title}</div>
                      {ev.subtitle && (
                        <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                          {ev.subtitle}
                        </div>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <ProvenanceBadge isDemo={ev.is_demo} />
                    <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                      {new Date(ev.timestamp).toLocaleString()}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
