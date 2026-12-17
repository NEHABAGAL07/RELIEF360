import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, Clock, Cpu, Flag, Radio, Satellite } from 'lucide-react';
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
        if (!cancelled) setEvents(res);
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
        return <Satellite className="h-3.5 w-3.5 text-cyan-400" />;
      case 'job':
        return <Cpu className="h-3.5 w-3.5 text-blue-400" />;
      case 'field_report':
        return <Flag className="h-3.5 w-3.5 text-amber-400" />;
      case 'alert':
        return <Radio className="h-3.5 w-3.5 text-red-400" />;
      default:
        return <Clock className="h-3.5 w-3.5 text-slate-400" />;
    }
  };

  return (
    <div className="shrink-0 border-t border-[#1c2c5c] bg-[#050b1a] text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between px-3 py-1.5 text-left hover:bg-[#0c1836]"
      >
        <div className="flex items-center gap-2">
          <Clock className="h-3.5 w-3.5 text-cyan-400" />
          <span className="font-semibold uppercase tracking-wider text-[11px] text-slate-200">
            Imagery &amp; Operations Timeline
          </span>
          <span className="font-mono text-[10px] text-slate-400">
            {loading ? 'loading...' : `${events.length} events`}
          </span>
        </div>
        {expanded ? (
          <ChevronDown className="h-4 w-4 text-slate-400" />
        ) : (
          <ChevronUp className="h-4 w-4 text-slate-400" />
        )}
      </button>

      {expanded && (
        <div className="max-h-40 overflow-y-auto border-t border-[#1c2c5c] px-3 py-2">
          {events.length === 0 ? (
            <div className="text-[11px] text-slate-400">
              No satellite scenes, processing jobs, or field events recorded for this incident yet.
            </div>
          ) : (
            <div className="flex gap-2 overflow-x-auto pb-1">
              {events.map((ev) => (
                <div
                  key={ev.id}
                  className="w-64 shrink-0 rounded border border-[#1c2c5c] bg-[#0a1530] p-2 space-y-1"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="flex items-center gap-1.5 font-medium text-slate-200 truncate">
                      {iconFor(ev.kind)}
                      <span className="truncate">{ev.title}</span>
                    </span>
                    {ev.is_demo && <ProvenanceBadge isDemo />}
                  </div>
                  {ev.subtitle && (
                    <div className="truncate text-[11px] text-slate-400" title={ev.subtitle}>
                      {ev.subtitle}
                    </div>
                  )}
                  <div className="flex items-center justify-between text-[10px] text-slate-500">
                    <span>{new Date(ev.timestamp).toLocaleString()}</span>
                    <span className="font-mono uppercase text-slate-300">{ev.status}</span>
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
