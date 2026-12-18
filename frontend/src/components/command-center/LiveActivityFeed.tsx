import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  Flag,
  Home,
  Radio,
  RefreshCw,
  Satellite,
  Shield,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { apiClient } from '../../api/client';
import type { ActivityEvent } from '../../types/relief360';
import { EmptyOrUnavailableState, ProvenanceBadge, SeverityBadge } from '../StatusBadges';

interface LiveActivityFeedProps {
  includeDemo?: boolean;
  incidentId?: string;
  onSelectEvent?: (ev: ActivityEvent) => void;
  onLiveEvents?: (events: ActivityEvent[]) => void;
}

type ConnectionState = 'connecting' | 'ws_live' | 'polling' | 'reconnecting' | 'offline';

function mergeDeduplicatedEvents(existing: ActivityEvent[], incoming: ActivityEvent[]): ActivityEvent[] {
  const map = new Map<string, ActivityEvent>();
  for (const ev of existing) map.set(ev.id, ev);
  for (const ev of incoming) map.set(ev.id, ev);
  return Array.from(map.values())
    .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
    .slice(0, 60);
}

export const LiveActivityFeed: React.FC<LiveActivityFeedProps> = ({
  includeDemo = true,
  incidentId,
  onSelectEvent,
  onLiveEvents,
}) => {
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [connState, setConnState] = useState<ConnectionState>('connecting');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastSync, setLastSync] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const onLiveEventsRef = useRef(onLiveEvents);
  onLiveEventsRef.current = onLiveEvents;

  const fetchPollingSnapshot = useCallback(
    async (isManual = false) => {
      if (isManual) setLoading(true);
      try {
        const res = await apiClient.getCommandCenterActivity({
          include_demo: includeDemo,
          incident_id: incidentId,
          limit: 50,
        });
        setEvents((prev) => mergeDeduplicatedEvents(prev, res.events));
        setLastSync(res.generated_at);
        setError(null);
        setConnState((prev) => (prev === 'ws_live' ? 'ws_live' : 'polling'));
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to fetch activity feed');
        setConnState((prev) => (prev === 'ws_live' ? 'ws_live' : 'offline'));
      } finally {
        setLoading(false);
      }
    },
    [includeDemo, incidentId]
  );

  useEffect(() => {
    let disposed = false;
    let attempt = 0;

    const clearTimers = () => {
      if (pollTimerRef.current) {
        window.clearInterval(pollTimerRef.current);
        pollTimerRef.current = null;
      }
      if (reconnectTimerRef.current) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
    };

    const startPollingFallback = () => {
      if (pollTimerRef.current) return;
      void fetchPollingSnapshot(false);
      pollTimerRef.current = window.setInterval(() => {
        void fetchPollingSnapshot(false);
      }, 15000);
    };

    const connectWs = () => {
      if (disposed) return;
      if (typeof WebSocket === 'undefined') {
        startPollingFallback();
        return;
      }

      try {
        const wsUrl = apiClient.getCommandCenterWsUrl({
          include_demo: includeDemo,
          incident_id: incidentId,
        });
        const ws = new WebSocket(wsUrl);
        wsRef.current = ws;
        setConnState(attempt > 0 ? 'reconnecting' : 'connecting');

        ws.onopen = () => {
          if (disposed) return;
          attempt = 0;
          setConnState('ws_live');
          setError(null);
          if (pollTimerRef.current) {
            window.clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
          }
        };

        ws.onmessage = (msg) => {
          if (disposed) return;
          try {
            const data = JSON.parse(msg.data) as {
              type: string;
              events?: ActivityEvent[];
              generated_at?: string;
              timestamp?: string;
              detail?: string;
            };
            if ((data.type === 'snapshot' || data.type === 'events') && Array.isArray(data.events)) {
              setEvents((prev) => mergeDeduplicatedEvents(prev, data.events || []));
              setLastSync(data.generated_at || new Date().toISOString());
              setLoading(false);
              setError(null);
              if (data.type === 'events' && (data.events?.length || 0) > 0) {
                onLiveEventsRef.current?.(data.events!);
              }
            } else if (data.type === 'heartbeat') {
              setLastSync(data.timestamp || new Date().toISOString());
            } else if (data.type === 'error' && data.detail) {
              setError(data.detail);
              setLoading(false);
            }
          } catch {
            // Ignore malformed frame
          }
        };

        ws.onerror = () => {
          if (!disposed) {
            startPollingFallback();
          }
        };

        ws.onclose = () => {
          if (disposed) return;
          wsRef.current = null;
          startPollingFallback();
          const backoffMs = Math.min(30000, 3000 * Math.pow(2, attempt));
          attempt += 1;
          setConnState('reconnecting');
          reconnectTimerRef.current = window.setTimeout(connectWs, backoffMs);
        };
      } catch {
        startPollingFallback();
      }
    };

    void fetchPollingSnapshot(true);
    connectWs();

    return () => {
      disposed = true;
      clearTimers();
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [fetchPollingSnapshot, includeDemo, incidentId]);

  const handleManualRefresh = () => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send('refresh');
    } else {
      void fetchPollingSnapshot(true);
    }
  };

  const iconForType = (type: string) => {
    switch (type) {
      case 'disaster_reported':
      case 'severity_changed':
        return <AlertTriangle className="h-3.5 w-3.5 text-red-600 dark:text-red-400" />;
      case 'alert_created':
        return <Bell className="h-3.5 w-3.5 text-orange-600 dark:text-orange-400" />;
      case 'rescue_started':
        return <Shield className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />;
      case 'rescue_completed':
      case 'incident_resolved':
        return <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />;
      case 'field_report_received':
        return <Flag className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />;
      case 'satellite_updated':
        return <Satellite className="h-3.5 w-3.5 text-blue-600 dark:text-blue-400" />;
      case 'shelter_activated':
        return <Home className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />;
      default:
        return <Radio className="h-3.5 w-3.5 text-[var(--text-muted)]" />;
    }
  };

  const connLabel: Record<ConnectionState, { text: string; style: string }> = {
    ws_live: { text: 'Live WebSocket', style: 'border-emerald-300 dark:border-emerald-500/40 bg-emerald-50 dark:bg-emerald-950/30 text-emerald-700 dark:text-emerald-300' },
    polling: { text: 'Polling Fallback', style: 'border-sky-300 dark:border-cyan-500/40 bg-sky-50 dark:bg-cyan-950/30 text-sky-700 dark:text-cyan-300' },
    connecting: { text: 'Connecting', style: 'border-[var(--border-strong)] bg-[var(--bg-muted)] text-[var(--text-secondary)]' },
    reconnecting: { text: 'Polling · Reconnecting WS', style: 'border-amber-300 dark:border-amber-500/40 bg-amber-50 dark:bg-amber-950/30 text-amber-700 dark:text-amber-300' },
    offline: { text: 'Offline', style: 'border-red-300 dark:border-red-500/40 bg-red-50 dark:bg-red-950/30 text-red-700 dark:text-red-300' },
  };

  return (
    <section
      aria-label="Live Activity Feed"
      className="flex h-[340px] sm:h-[420px] flex-col rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] backdrop-blur-sm overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-3 py-2">
        <div className="flex items-center gap-2">
          <Radio className="h-4 w-4 text-sky-600 dark:text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
            Live Activity Feed
          </h2>
          <span
            className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium ${connLabel[connState].style}`}
          >
            {connState === 'offline' ? (
              <WifiOff className="h-2.5 w-2.5" />
            ) : (
              <Wifi className="h-2.5 w-2.5" />
            )}
            {connLabel[connState].text}
          </span>
        </div>

        <div className="flex items-center gap-2">
          {lastSync && (
            <span className="hidden sm:inline font-mono-data text-[10px] text-[var(--text-muted)]">
              {new Date(lastSync).toLocaleTimeString()}
            </span>
          )}
          <button
            type="button"
            onClick={handleManualRefresh}
            aria-label="Refresh activity feed"
            className="rounded border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2.5 space-y-2 text-xs">
        {error && (
          <EmptyOrUnavailableState
            title="Activity Stream Connection Issue"
            description={error}
            tone="warning"
          />
        )}

        {!loading && events.length === 0 && !error && (
          <EmptyOrUnavailableState
            title="No Recorded Activity"
            description="No disaster reports, alerts, field updates, or rescue operations recorded yet."
          />
        )}

        {events.map((ev) => (
          <div
            key={ev.id}
            onClick={() => onSelectEvent?.(ev)}
            className={`rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1 transition-colors ${
              onSelectEvent ? 'cursor-pointer hover:border-[var(--accent-primary)]' : ''
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-1.5 font-medium text-[var(--text-primary)]">
                {iconForType(ev.activity_type)}
                <span className="text-[11px] uppercase tracking-wide text-sky-700 dark:text-cyan-300">
                  {ev.activity_type.replace(/_/g, ' ')}
                </span>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <SeverityBadge severity={ev.severity} />
                <ProvenanceBadge isDemo={ev.is_demo} verificationStatus={ev.verification_status} />
              </div>
            </div>

            <div className="text-[11px] text-[var(--text-secondary)] leading-snug">{ev.description}</div>

            <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-[var(--text-muted)]">
              <span className="truncate">
                {ev.location} · {ev.source}
              </span>
              <span className="font-mono-data">{new Date(ev.timestamp).toLocaleString()}</span>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
};
