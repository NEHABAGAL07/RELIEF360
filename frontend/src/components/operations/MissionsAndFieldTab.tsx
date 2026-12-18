import React from 'react';
import { Flag, Plus, Users } from 'lucide-react';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../StatusBadges';

interface MissionsTabProps {
  missions: Array<Record<string, any>>;
  onOpenMissionModal: () => void;
  onUpdateMissionStatus: (missionId: string, nextStatus: string) => void;
}

export const MissionsTab: React.FC<MissionsTabProps> = ({
  missions,
  onOpenMissionModal,
  onUpdateMissionStatus,
}) => {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
          Active Missions ({missions.length})
        </span>
        <button
          type="button"
          onClick={onOpenMissionModal}
          className="r360-btn-primary inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium"
        >
          <Plus className="h-3 w-3" />
          Dispatch Mission
        </button>
      </div>
      {missions.length === 0 ? (
        <EmptyOrUnavailableState
          title="No Active Missions"
          description="Dispatch a rescue mission to coordinate boat, medical, or evacuation units."
        />
      ) : (
        <div className="space-y-2">
          {missions.map((m) => (
            <div
              key={m.id}
              className="r360-panel flex items-center justify-between gap-2 rounded-xl p-3"
            >
              <div className="min-w-0">
                <div className="truncate font-medium text-[var(--text-primary)]">{m.title}</div>
                <div className="text-[10px] text-[var(--text-muted)]">
                  {m.priority_level} · {m.route_status}
                </div>
              </div>
              <select
                aria-label={`Mission status for ${m.title}`}
                value={m.status || 'planned'}
                onChange={(e) => onUpdateMissionStatus(m.id, e.target.value)}
                className="r360-input shrink-0 rounded-md px-2 py-1 text-[11px]"
              >
                <option value="planned">planned</option>
                <option value="dispatched">dispatched</option>
                <option value="active">active</option>
                <option value="rerouted">rerouted</option>
                <option value="completed">completed</option>
                <option value="cancelled">cancelled</option>
              </select>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

interface FieldReportsTabProps {
  fieldReports: Array<Record<string, any>>;
  onOpenFieldModal: () => void;
}

export const FieldReportsTab: React.FC<FieldReportsTabProps> = ({
  fieldReports,
  onOpenFieldModal,
}) => {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
          <Users className="h-3.5 w-3.5" />
          Field Confirmations ({fieldReports.length})
        </div>
        <button
          type="button"
          onClick={onOpenFieldModal}
          className="r360-btn-action inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium"
        >
          <Flag className="h-3 w-3" />
          New Field Report
        </button>
      </div>
      {fieldReports.length === 0 ? (
        <EmptyOrUnavailableState
          title="No Field Confirmations"
          description="Log verified bridge closures, road blockages, or rescue requests to dynamically update routing."
        />
      ) : (
        <div className="space-y-2">
          {fieldReports.map((fr) => (
            <div key={fr.id} className="r360-panel rounded-xl p-3 space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-medium text-[var(--text-primary)]">{fr.reporter_name}</span>
                <ProvenanceBadge isDemo={fr.is_demo} dataRole={fr.data_role} />
              </div>
              <div className="text-[var(--text-secondary)]">{fr.summary}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
