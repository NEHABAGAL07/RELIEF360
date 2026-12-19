import React from 'react';
import { Link } from 'react-router-dom';
import {
  Ambulance,
  ArrowUpRight,
  Building2,
  ClipboardList,
  Home,
  MapPin,
  Package,
  RefreshCw,
  Shield,
} from 'lucide-react';
import type { OperationsStatusResponse } from '../../types/relief360';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../StatusBadges';

interface EmergencyOperationsPanelProps {
  operations: OperationsStatusResponse | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
  onFocusCoords?: (coords: [number, number]) => void;
  embedded?: boolean;
}

export const EmergencyOperationsPanel: React.FC<EmergencyOperationsPanelProps> = ({
  operations,
  loading,
  error,
  onRefresh,
  onFocusCoords,
  embedded = false,
}) => {
  const teams = operations?.rescue_teams;
  const requests = operations?.rescue_requests;
  const hospitals = operations?.hospitals;
  const shelters = operations?.relief_shelters;
  const categories = operations?.resources?.categories;

  return (
    <section
      aria-label="Emergency Operations Status"
      className={`r360-panel flex flex-col overflow-hidden rounded-xl ${
        embedded ? 'h-full' : 'h-[420px]'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <Shield className="h-4 w-4 shrink-0 text-[#24563B] dark:text-[#A5AAA6]" />
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="truncate text-sm font-semibold text-[var(--text-primary)]">
                Response Operations
              </h2>
              {operations?.has_demo_data && <ProvenanceBadge isDemo />}
            </div>
            <p className="truncate text-[11px] text-[var(--text-muted)]">
              Team deployments, rescue requests, shelters, and resources
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <Link
            to="/rescue"
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]"
          >
            <span>Rescue Ops</span>
            <ArrowUpRight className="h-3 w-3" />
          </Link>
          <button
            type="button"
            onClick={onRefresh}
            aria-label="Refresh operations status"
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      <div className="r360-scroll-contain flex-1 overflow-y-auto p-4 text-xs space-y-3.5">
        {error && (
          <EmptyOrUnavailableState
            title="Operations Status Unavailable"
            description={error}
            tone="error"
          />
        )}

        {!error && !operations && loading && (
          <div className="space-y-2.5">
            <div className="r360-skeleton h-20 rounded-lg" />
            <div className="r360-skeleton h-20 rounded-lg" />
          </div>
        )}

        {!error && operations && (
          <>
            {/* Top 4 Operational Readiness Blocks */}
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {/* Rescue Teams */}
              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2">
                <div className="flex items-center justify-between text-[11px] font-semibold text-[var(--accent-text)]">
                  <span className="flex items-center gap-1.5">
                    <Shield className="h-3.5 w-3.5" /> Rescue Teams
                  </span>
                  <span className="font-mono-data text-[var(--text-primary)]">
                    {teams?.total_registered ?? 0}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1.5 text-center text-[10px]">
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Available</div>
                    <div className="font-mono-data font-bold text-[var(--status-resolved-text)]">
                      {teams?.available ?? 0}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Deployed</div>
                    <div className="font-mono-data font-bold text-[var(--accent-text)]">
                      {teams?.deployed ?? 0}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Unavail.</div>
                    <div className="font-mono-data font-bold text-[var(--text-secondary)]">
                      {teams?.unavailable ?? 0}
                    </div>
                  </div>
                </div>
              </div>

              {/* Rescue Requests */}
              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2">
                <div className="flex items-center justify-between text-[11px] font-semibold text-[var(--status-high-text)]">
                  <span className="flex items-center gap-1.5">
                    <ClipboardList className="h-3.5 w-3.5" /> Rescue Requests
                  </span>
                  <span className="font-mono-data text-[var(--text-primary)]">
                    {requests?.total ?? 0}
                  </span>
                </div>
                <div className="grid grid-cols-4 gap-1 text-center text-[10px]">
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Pending</div>
                    <div className="font-mono-data font-bold text-[var(--status-high-text)]">
                      {requests?.pending ?? 0}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">High</div>
                    <div className="font-mono-data font-bold text-[var(--status-critical-text)]">
                      {requests?.high_priority ?? 0}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Assigned</div>
                    <div className="font-mono-data font-bold text-[var(--accent-text)]">
                      {requests?.assigned ?? 0}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Done</div>
                    <div className="font-mono-data font-bold text-[var(--status-resolved-text)]">
                      {requests?.completed ?? 0}
                    </div>
                  </div>
                </div>
              </div>

              {/* Hospitals */}
              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2">
                <div className="flex items-center justify-between text-[11px] font-semibold text-[var(--status-info-text)]">
                  <span className="flex items-center gap-1.5">
                    <Building2 className="h-3.5 w-3.5" /> Hospitals
                  </span>
                  <span className="font-mono-data text-[var(--text-primary)]">
                    {hospitals?.total ?? 0}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1.5 text-center text-[10px]">
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Operational</div>
                    <div className="font-mono-data font-bold text-[var(--status-resolved-text)]">
                      {hospitals?.operational ?? 0}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Unavail.</div>
                    <div className="font-mono-data font-bold text-[var(--status-critical-text)]">
                      {hospitals?.reported_unavailable ?? 0}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Capacity</div>
                    <div className="font-mono-data font-bold text-[var(--text-secondary)]">
                      {hospitals?.capacity_total ?? 'N/A'}
                    </div>
                  </div>
                </div>
              </div>

              {/* Relief Shelters */}
              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2">
                <div className="flex items-center justify-between text-[11px] font-semibold text-[var(--status-resolved-text)]">
                  <span className="flex items-center gap-1.5">
                    <Home className="h-3.5 w-3.5" /> Relief Shelters
                  </span>
                  <span className="font-mono-data text-[var(--text-primary)]">
                    {shelters?.active_shelters ?? 0} active
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1.5 text-center text-[10px]">
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Capacity</div>
                    <div className="font-mono-data font-bold text-[var(--text-secondary)]">
                      {shelters?.total_capacity ?? 'N/A'}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Occupancy</div>
                    <div className="font-mono-data font-bold text-[var(--status-high-text)]">
                      {shelters?.occupancy ?? 'N/A'}
                    </div>
                  </div>
                  <div className="rounded-md bg-[var(--bg-muted)] p-1.5">
                    <div className="text-[var(--text-muted)]">Free Cap.</div>
                    <div className="font-mono-data font-bold text-[var(--status-resolved-text)]">
                      {shelters?.available_capacity ?? 'N/A'}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Resources Breakdown */}
            <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold text-[var(--text-secondary)]">
                <span className="flex items-center gap-1.5">
                  <Package className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                  Resource Allocation
                </span>
                <Link
                  to="/resources"
                  className="text-[10px] font-medium text-[var(--accent-text)] hover:underline"
                >
                  Manage Inventory →
                </Link>
              </div>
              <div className="grid grid-cols-2 gap-1.5 text-[10px] sm:grid-cols-5">
                {[
                  { key: 'rescue_boats', label: 'Boats' },
                  { key: 'ambulances', label: 'Ambulances' },
                  { key: 'emergency_vehicles', label: 'Vehicles' },
                  { key: 'medical_supplies', label: 'Medical Kits' },
                  { key: 'food_and_water', label: 'Food & Water' },
                ].map((cat) => {
                  const b = categories?.[cat.key as keyof typeof categories];
                  const hasRecords = Boolean(b && b.items_count > 0);
                  return (
                    <div
                      key={cat.key}
                      className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] p-2"
                    >
                      <div className="truncate text-[var(--text-muted)]">{cat.label}</div>
                      <div className="mt-0.5 font-mono-data text-xs font-semibold text-[var(--text-primary)]">
                        {hasRecords ? `${b!.remaining} free` : 'N/A'}
                      </div>
                      <div className="font-mono-data text-[9px] text-[var(--text-muted)]">
                        {hasRecords ? `${b!.allocated}/${b!.available} alloc` : 'Not logged'}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Active / Last Reported Team Snapshots */}
            <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-1 text-[10px]">
                <span className="flex items-center gap-1 font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                  <Ambulance className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                  Team Deployments
                </span>
                {teams?.gps_notice && (
                  <span className="text-[var(--text-muted)]">{teams.gps_notice}</span>
                )}
              </div>

              {!teams || teams.teams.length === 0 ? (
                <div className="text-[11px] text-[var(--text-muted)]">No rescue teams registered.</div>
              ) : (
                <div className="space-y-1.5">
                  {teams.teams.slice(0, 6).map((t) => (
                    <div
                      key={t.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1.5 text-[11px]"
                    >
                      <div className="flex min-w-0 items-center gap-2">
                        <span className="truncate font-medium text-[var(--text-primary)]">
                          {t.name}
                        </span>
                        <span className="r360-badge-info rounded px-1.5 py-0.5 font-mono-data text-[9px] uppercase">
                          {t.status}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 font-mono-data text-[10px] text-[var(--text-muted)]">
                        {t.last_reported_coords ? (
                          <button
                            type="button"
                            onClick={() => onFocusCoords?.(t.last_reported_coords!)}
                            className="flex items-center gap-1 text-[var(--accent-text)] hover:underline"
                          >
                            <MapPin className="h-3 w-3" />
                            {t.last_reported_coords[1].toFixed(3)}, {t.last_reported_coords[0].toFixed(3)}
                          </button>
                        ) : (
                          <span>Coords N/A</span>
                        )}
                        <span>
                          {t.last_reported_at
                            ? new Date(t.last_reported_at).toLocaleTimeString()
                            : 'N/A'}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </section>
  );
};
