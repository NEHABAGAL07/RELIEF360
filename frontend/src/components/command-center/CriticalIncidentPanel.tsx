import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowUpRight,
  Clock,
  Crosshair,
  MapPin,
  Shield,
  Users,
  Waves,
} from 'lucide-react';
import type { Incident } from '../../types/relief360';
import type { PrimaryIncidentFocus } from '../../utils/operationalStatus';
import { EmptyOrUnavailableState, HazardBadge, ProvenanceBadge, SeverityBadge } from '../StatusBadges';

interface CriticalIncidentPanelProps {
  focus: PrimaryIncidentFocus | null;
  incidents: Incident[];
  activeIncidentId?: string;
  loading?: boolean;
  onSelectIncident: (incidentId: string) => void;
  onFlyToIncident?: (coords: [number, number]) => void;
}

export const CriticalIncidentPanel: React.FC<CriticalIncidentPanelProps> = ({
  focus,
  incidents,
  activeIncidentId,
  loading = false,
  onSelectIncident,
  onFlyToIncident,
}) => {
  const navigate = useNavigate();

  return (
    <section
      aria-label="Critical Incident Panel"
      className="r360-panel flex h-full flex-col overflow-hidden rounded-xl"
    >
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0 text-[#8F252D]" />
          <div className="min-w-0">
            <h2 className="truncate text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
              Critical Incident Focus
            </h2>
            <p className="truncate text-[11px] text-[var(--text-muted)]">
              Priority emergency context &amp; response
            </p>
          </div>
        </div>
        {focus?.coordinates && onFlyToIncident && (
          <button
            type="button"
            onClick={() => onFlyToIncident(focus.coordinates!)}
            className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]"
          >
            <Crosshair className="h-3 w-3 text-[#24563B] dark:text-[#A5AAA6]" />
            <span>Locate</span>
          </button>
        )}
      </div>

      <div className="r360-scroll-contain flex-1 overflow-y-auto p-3.5 text-xs space-y-2.5">
        {loading && !focus ? (
          <div className="space-y-3">
            <div className="r360-skeleton h-20 rounded-lg" />
            <div className="r360-skeleton h-24 rounded-lg" />
          </div>
        ) : !focus ? (
          <EmptyOrUnavailableState
            title="No Critical Incident Selected"
            description="Switch to Archive / Ops DB or create a new operational incident to inspect live response context."
          />
        ) : (
          <>
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-1.5">
                <SeverityBadge severity={focus.severity} />
                <HazardBadge hazard={focus.hazardType} />
                {focus.isDemo && <ProvenanceBadge isDemo />}
              </div>
              <h3 className="text-sm font-semibold leading-snug text-[var(--text-primary)]">
                {focus.title}
              </h3>
              <div className="flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
                <MapPin className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">{focus.location}</span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                <div className="flex items-center gap-1 text-[10px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  <Clock className="h-3 w-3" />
                  <span>Detected</span>
                </div>
                <div className="mt-0.5 font-mono-data text-[11px] font-medium text-[var(--text-primary)]">
                  {focus.detectedAt ? new Date(focus.detectedAt).toLocaleString() : 'Unavailable'}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                <div className="flex items-center gap-1 text-[10px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  <Users className="h-3 w-3" />
                  <span>Affected Pop.</span>
                </div>
                <div className="mt-0.5 font-mono-data text-xs font-semibold text-[var(--text-primary)]">
                  {focus.affectedPopulation !== null
                    ? focus.affectedPopulation.toLocaleString()
                    : 'N/A'}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                <div className="flex items-center gap-1 text-[10px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  <Waves className="h-3 w-3" />
                  <span>Flood Extent</span>
                </div>
                <div className="mt-0.5 font-mono-data text-xs font-semibold text-[var(--text-primary)]">
                  {focus.floodAreaKm2 !== null ? `${focus.floodAreaKm2} km²` : 'Not analyzed'}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                <div className="flex items-center gap-1 text-[10px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  <Shield className="h-3 w-3" />
                  <span>Response</span>
                </div>
                <div className="mt-0.5 font-mono-data text-[11px] font-medium uppercase text-[var(--accent-text)]">
                  {focus.status} · {focus.activeMissionsCount} missions
                </div>
              </div>
            </div>

            <div className="rounded-lg border border-[var(--border-subtle)] border-l-[3px] border-l-[#183D2B] bg-[var(--bg-surface)] p-2.5 dark:border-l-[#24563B]">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Recommended Action
              </div>
              <p className="mt-0.5 text-xs leading-snug text-[var(--text-primary)]">
                {focus.recommendedAction}
              </p>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => navigate('/rescue')}
                className="r360-btn-primary inline-flex items-center justify-center gap-1 rounded-lg px-3 py-1.5 text-[11px] font-medium"
              >
                <span>Dispatch Teams</span>
                <ArrowUpRight className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => navigate('/impact')}
                className="inline-flex items-center justify-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]"
              >
                <span>Impact Analysis</span>
                <ArrowUpRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </>
        )}

        {incidents.length > 1 && (
          <div className="border-t border-[var(--border-subtle)] pt-3">
            <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              Switch Incident Focus ({incidents.length})
            </div>
            <div className="space-y-1">
              {incidents.slice(0, 4).map((inc) => {
                const selected = (activeIncidentId || focus?.id) === inc.id;
                return (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => onSelectIncident(inc.id)}
                    className={`flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-left text-[11px] transition-colors ${
                      selected
                        ? 'bg-[#183D2B] text-[#FFFFFF]'
                        : 'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]'
                    }`}
                  >
                    <span className="truncate font-medium">{inc.name}</span>
                    <span className="shrink-0 font-mono-data text-[10px] uppercase opacity-80">
                      {inc.severity || inc.hazard_type}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </section>
  );
};

