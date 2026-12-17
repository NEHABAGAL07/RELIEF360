import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Clock, Database, MapPin, Shield, Users, X } from 'lucide-react';
import type { NationalIncidentMarkerDetail } from '../../types/relief360';
import { HazardBadge, ProvenanceBadge, SeverityBadge } from '../StatusBadges';

interface IncidentDetailDrawerProps {
  incident: NationalIncidentMarkerDetail | null;
  onClose: () => void;
}

export const IncidentDetailDrawer: React.FC<IncidentDetailDrawerProps> = ({
  incident,
  onClose,
}) => {
  const navigate = useNavigate();
  if (!incident) return null;

  return (
    <aside
      aria-label="Incident details"
      className="flex h-full w-full flex-col border-l border-[var(--border-subtle)] bg-[var(--bg-panel)] text-xs text-[var(--text-secondary)]"
    >
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3 py-2.5">
        <div className="flex items-center gap-1.5 min-w-0">
          <MapPin className="h-4 w-4 shrink-0 text-sky-600 dark:text-cyan-400" />
          <span className="truncate font-semibold uppercase tracking-wide text-[11px] text-[var(--text-primary)]">
            Incident Detail
          </span>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close incident details"
          className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--bg-muted)] hover:text-[var(--text-primary)]"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3">
        <div>
          <div className="flex flex-wrap items-center gap-1.5">
            <SeverityBadge severity={incident.severity} />
            <HazardBadge hazard={incident.hazard_type} />
            <ProvenanceBadge
              isDemo={incident.is_demo}
              mode={incident.mode}
              dataRole={incident.data_role}
              verificationStatus={incident.verification_status}
            />
          </div>
          <h3 className="mt-1.5 text-sm font-semibold text-[var(--text-primary)]">{incident.name}</h3>
          <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">{incident.location}</div>
        </div>

        <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-2.5 space-y-1.5">
          <div className="flex justify-between gap-2 border-b border-[var(--border-subtle)] pb-1">
            <span className="text-[var(--text-muted)]">Current Status</span>
            <span className="font-mono-data uppercase text-sky-700 dark:text-cyan-300">{incident.status}</span>
          </div>
          <div className="flex justify-between gap-2 border-b border-[var(--border-subtle)] pb-1">
            <span className="text-[var(--text-muted)]">Coordinates</span>
            <span className="font-mono-data text-[var(--text-primary)]">
              {incident.coordinates[1].toFixed(4)}, {incident.coordinates[0].toFixed(4)}
            </span>
          </div>
          <div className="flex justify-between gap-2 border-b border-[var(--border-subtle)] pb-1">
            <span className="text-[var(--text-muted)] flex items-center gap-1">
              <Users className="h-3 w-3" /> Affected Population
            </span>
            <span className="font-mono-data text-[var(--text-primary)]">
              {incident.affected_population !== null && incident.affected_population !== undefined
                ? incident.affected_population.toLocaleString()
                : 'Unavailable'}
            </span>
          </div>
          <div className="flex justify-between gap-2 border-b border-[var(--border-subtle)] pb-1">
            <span className="text-[var(--text-muted)]">Mapped Flood Extent</span>
            <span className="font-mono-data text-blue-700 dark:text-blue-300">
              {incident.flood_area_km2 !== null && incident.flood_area_km2 !== undefined
                ? `${incident.flood_area_km2} km²`
                : 'Not analyzed'}
            </span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[var(--text-muted)] flex items-center gap-1">
              <Clock className="h-3 w-3" /> Reported Time
            </span>
            <span className="font-mono-data text-[11px] text-[var(--text-secondary)]">
              {incident.reported_at ? new Date(incident.reported_at).toLocaleString() : 'N/A'}
            </span>
          </div>
        </div>

        <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
            <Database className="h-3 w-3 text-sky-600 dark:text-cyan-400" />
            Source &amp; Verification
          </div>
          <div className="text-[var(--text-secondary)]">{incident.source_data}</div>
          <div className="text-[11px] text-[var(--text-muted)]">
            Verification: <span className="font-mono-data text-[var(--text-secondary)]">{incident.verification_status}</span>
          </div>
        </div>

        <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-2">
          <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
            <span className="flex items-center gap-1.5">
              <Shield className="h-3 w-3 text-sky-600 dark:text-cyan-400" />
              Related Response Operations
            </span>
            <span className="font-mono-data text-sky-700 dark:text-cyan-300">
              {incident.active_missions_count} missions · {incident.rescue_teams_count} teams
            </span>
          </div>

          {incident.missions_summary && incident.missions_summary.length > 0 ? (
            <div className="space-y-1">
              {incident.missions_summary.map((m) => (
                <div
                  key={m.id}
                  className="flex items-center justify-between rounded bg-[var(--bg-muted)] px-2 py-1 text-[11px]"
                >
                  <span className="truncate text-[var(--text-secondary)]">{m.title}</span>
                  <span className="ml-2 shrink-0 font-mono-data text-[10px] uppercase text-sky-700 dark:text-cyan-300">
                    {m.status}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-[11px] text-[var(--text-muted)]">
              No active rescue missions registered for this incident yet.
            </div>
          )}

          <div className="grid grid-cols-2 gap-1.5 pt-1">
            <button
              type="button"
              onClick={() => navigate('/rescue')}
              className="rounded border border-sky-300 dark:border-cyan-500/40 bg-sky-50 dark:bg-cyan-500/15 px-2 py-1 text-[11px] font-medium text-sky-800 dark:text-cyan-200 hover:bg-sky-100 dark:hover:bg-cyan-500/25"
            >
              Rescue Ops
            </button>
            <button
              type="button"
              onClick={() => navigate('/impact')}
              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-muted)] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]"
            >
              Impact View
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
};
