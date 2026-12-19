import React from 'react';
import { Activity, Clock, FileText, Shield, X } from 'lucide-react';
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
  return (
    <>
      {open && (
        <div
          aria-hidden="true"
          onClick={onClose}
          className="fixed inset-0 z-40 bg-black/45 backdrop-blur-[1px]"
        />
      )}
      <aside
        aria-label="Activity and Situation Reports Drawer"
        className={`r360-panel fixed inset-y-0 right-0 z-50 flex w-full max-w-2xl flex-col border-l shadow-2xl transition-transform duration-200 ${
          open ? 'translate-x-0 pointer-events-auto' : 'translate-x-full pointer-events-none'
        }`}
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Operations Stream &amp; Situation Report
            </h2>
            <p className="text-[11px] text-[var(--text-muted)]">
              Real-time events, team readiness snapshot, verified briefs, and imagery timeline
            </p>
          </div>
          <button
            type="button"
            aria-label="Close activity drawer"
            onClick={onClose}
            className="rounded-md p-1.5 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-4 py-2 text-xs">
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
              onClick={() => setDrawerTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[11px] font-medium transition-colors ${
                drawerTab === id
                  ? 'bg-[var(--accent-surface)] text-[var(--accent-text)] ring-1 ring-inset ring-[var(--accent-primary)]/30'
                  : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        <div className="r360-scroll-contain flex-1 overflow-y-auto p-4">
          {open && (
            <>
              <div className={drawerTab === 'activity' ? 'block' : 'hidden'}>
                <LiveActivityFeed
                  includeDemo={includeDemo}
                  incidentId={scopedIncidentId}
                  onSelectEvent={(ev) => {
                    onSelectActivityEvent(ev);
                    onClose();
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
                    onClose();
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
            </>
          )}
        </div>
      </aside>
    </>
  );
};
