import React, { useEffect } from 'react';
import { Activity, ArrowLeft, Clock, FileText, Shield, X } from 'lucide-react';
import type {
  ActivityEvent,
  OperationsStatusResponse,
  SituationReportResponse,
} from '../../types/relief360';
import { TimelineStrip } from '../TimelineStrip';
import { EmergencyOperationsPanel } from './EmergencyOperationsPanel';
import { LiveActivityFeed } from './LiveActivityFeed';
import { SituationReportPanel } from './SituationReportPanel';

export type CommandCenterDrawerTab = 'activity' | 'operations' | 'sitrep' | 'timeline';

interface CommandCenterDrawerProps {
  open: boolean;
  onClose: () => void;
  drawerTab: CommandCenterDrawerTab;
  setDrawerTab: React.Dispatch<React.SetStateAction<CommandCenterDrawerTab>>;
  includeDemo: boolean;
  scopedIncidentId?: string;
  activeIncidentId?: string;
  onSelectActivityEvent: (ev: ActivityEvent) => void;
  onLiveEventsRefresh: () => void;
  operations: OperationsStatusResponse | null;
  opsLoading: boolean;
  opsError: string | null;
  onRefreshOperations: () => void;
  onFocusCoords: (coords: [number, number]) => void;
  situationReport: SituationReportResponse | null;
  reportLoading: boolean;
  reportGenerating: boolean;
  reportError: string | null;
  onGenerateSitRep: () => void;
  onMarkReviewed: (id: string, reviewer: string) => void;
}

export const CommandCenterDrawer: React.FC<CommandCenterDrawerProps> = ({
  open,
  onClose,
  drawerTab,
  setDrawerTab,
  includeDemo,
  scopedIncidentId,
  activeIncidentId,
  onSelectActivityEvent,
  onLiveEventsRefresh,
  operations,
  opsLoading,
  opsError,
  onRefreshOperations,
  onFocusCoords,
  situationReport,
  reportLoading,
  reportGenerating,
  reportError,
  onGenerateSitRep,
  onMarkReviewed,
}) => {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const handleViewportFocusCloseOnMobile = () => {
    if (typeof window !== 'undefined' && window.innerWidth < 768) {
      onClose();
    }
  };

  return (
    <aside
      aria-label="Activity and Situation Reports Workspace"
      className="r360-panel fixed inset-0 z-50 flex min-w-0 min-h-0 flex-col overflow-hidden bg-[var(--bg-panel)] md:static md:inset-auto md:z-10 md:h-full md:w-full md:rounded-xl md:border md:shadow-none"
    >
      <div className="flex shrink-0 items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <button
            type="button"
            onClick={onClose}
            aria-label="Back to Command Center map"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)] md:hidden"
          >
            <ArrowLeft className="h-4 w-4" />
          </button>
          <div className="min-w-0">
            <h2 className="truncate text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
              Activity &amp; Situation Report
            </h2>
            <p className="truncate text-[11px] text-[var(--text-muted)]">
              Live stream, team readiness, SitRep &amp; timeline
            </p>
          </div>
        </div>
        <button
          type="button"
          aria-label="Close activity drawer"
          onClick={onClose}
          className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]"
        >
          <X className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Close</span>
        </button>
      </div>

      <div
        role="tablist"
        aria-label="Activity and Situation Report views"
        className="flex shrink-0 flex-wrap gap-1 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs"
      >
        {(
          [
            ['activity', 'Live Activity', Activity],
            ['operations', 'Ops Snapshot', Shield],
            ['sitrep', 'Situation Report', FileText],
            ['timeline', 'Timeline', Clock],
          ] as const
        ).map(([id, label, Icon]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={drawerTab === id}
            onClick={() => setDrawerTab(id)}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
              drawerTab === id
                ? 'bg-[var(--accent-surface)] text-[var(--accent-text)] ring-1 ring-inset ring-[var(--accent-primary)]/30'
                : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      <div className="r360-scroll-contain min-h-0 flex-1 overflow-y-auto p-3.5">
        <div className={drawerTab === 'activity' ? 'block' : 'hidden'}>
          <LiveActivityFeed
            includeDemo={includeDemo}
            incidentId={scopedIncidentId}
            onSelectEvent={(ev) => {
              onSelectActivityEvent(ev);
              handleViewportFocusCloseOnMobile();
            }}
            onLiveEvents={onLiveEventsRefresh}
          />
        </div>

        <div className={drawerTab === 'operations' ? 'block' : 'hidden'}>
          <EmergencyOperationsPanel
            operations={operations}
            loading={opsLoading}
            error={opsError}
            onRefresh={onRefreshOperations}
            onFocusCoords={(coords) => {
              onFocusCoords(coords);
              handleViewportFocusCloseOnMobile();
            }}
          />
        </div>

        <div className={drawerTab === 'sitrep' ? 'block' : 'hidden'}>
          <SituationReportPanel
            report={situationReport}
            loading={reportLoading}
            generating={reportGenerating}
            error={reportError}
            onGenerate={onGenerateSitRep}
            onMarkReviewed={onMarkReviewed}
          />
        </div>

        <div className={drawerTab === 'timeline' ? 'block' : 'hidden'}>
          <TimelineStrip incidentId={activeIncidentId} />
        </div>
      </div>
    </aside>
  );
};
