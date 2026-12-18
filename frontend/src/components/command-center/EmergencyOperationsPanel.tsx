import React from 'react';
import {
  Ambulance,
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
}

export const EmergencyOperationsPanel: React.FC<EmergencyOperationsPanelProps> = ({
  operations,
  loading,
  error,
  onRefresh,
  onFocusCoords,
}) => {
  return (
    <section
      aria-label="Emergency Operations Status"
      className="flex h-[420px] flex-col rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] backdrop-blur-sm overflow-hidden"
    >
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3 py-2">
        <div className="flex items-center gap-2">
          <Shield className="h-4 w-4 text-sky-600 dark:text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
            Emergency Operations Status
          </h2>
          {operations?.has_demo_data && <ProvenanceBadge isDemo />}
        </div>
        <button
          type="button"
          onClick={onRefresh}
          aria-label="Refresh operations status"
          className="rounded border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-3 text-xs space-y-3">
        {error && (
          <EmptyOrUnavailableState
            title="Operations Status Unavailable"
            description={error}
            tone="error"
          />
        )}

        {!error && !operations && loading && (
          <div className="text-[var(--text-muted)]">Loading operational readiness telemetry...</div>
        )}

        {!error && operations && (
          <>
            {/* Top 4 Readiness Blocks */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {/* Rescue Teams */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-semibold text-sky-700 dark:text-cyan-300">
                  <span className="flex items-center gap-1.5">
                    <Shield className="h-3.5 w-3.5" /> RESCUE TEAMS
                  </span>
                  <span className="font-mono-data text-[var(--text-primary)]">
                    {operations.rescue_teams.total_registered}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1 text-center text-[10px]">
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Available</div>
                    <div className="font-mono-data font-bold text-emerald-700 dark:text-emerald-300">
                      {operations.rescue_teams.available}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Deployed</div>
                    <div className="font-mono-data font-bold text-sky-700 dark:text-cyan-300">
                      {operations.rescue_teams.deployed}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Unavail.</div>
                    <div className="font-mono-data font-bold text-[var(--text-secondary)]">
                      {operations.rescue_teams.unavailable}
                    </div>
                  </div>
                </div>
              </div>

              {/* Rescue Requests */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                  <span className="flex items-center gap-1.5">
                    <ClipboardList className="h-3.5 w-3.5" /> RESCUE REQUESTS
                  </span>
                  <span className="font-mono-data text-[var(--text-primary)]">
                    {operations.rescue_requests.total}
                  </span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-1 text-center text-[10px]">
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Pending</div>
                    <div className="font-mono-data font-bold text-amber-700 dark:text-amber-300">
                      {operations.rescue_requests.pending}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">High Pri</div>
                    <div className="font-mono-data font-bold text-red-600 dark:text-red-400">
                      {operations.rescue_requests.high_priority}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Assigned</div>
                    <div className="font-mono-data font-bold text-sky-700 dark:text-cyan-300">
                      {operations.rescue_requests.assigned}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Done</div>
                    <div className="font-mono-data font-bold text-emerald-700 dark:text-emerald-300">
                      {operations.rescue_requests.completed}
                    </div>
                  </div>
                </div>
              </div>

              {/* Hospitals */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">
                  <span className="flex items-center gap-1.5">
                    <Building2 className="h-3.5 w-3.5" /> HOSPITALS
                  </span>
                  <span className="font-mono-data text-[var(--text-primary)]">{operations.hospitals.total}</span>
                </div>
                <div className="grid grid-cols-3 gap-1 text-center text-[10px]">
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Operational</div>
                    <div className="font-mono-data font-bold text-emerald-700 dark:text-emerald-300">
                      {operations.hospitals.operational}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Unavail.</div>
                    <div className="font-mono-data font-bold text-red-600 dark:text-red-400">
                      {operations.hospitals.reported_unavailable}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Capacity</div>
                    <div className="font-mono-data font-bold text-[var(--text-secondary)]">
                      {operations.hospitals.capacity_total ?? 'N/A'}
                    </div>
                  </div>
                </div>
              </div>

              {/* Relief Shelters */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-semibold text-teal-700 dark:text-teal-300">
                  <span className="flex items-center gap-1.5">
                    <Home className="h-3.5 w-3.5" /> RELIEF SHELTERS
                  </span>
                  <span className="font-mono-data text-[var(--text-primary)]">
                    {operations.relief_shelters.active_shelters} active
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1 text-center text-[10px]">
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Capacity</div>
                    <div className="font-mono-data font-bold text-[var(--text-secondary)]">
                      {operations.relief_shelters.total_capacity ?? 'N/A'}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Occupancy</div>
                    <div className="font-mono-data font-bold text-amber-700 dark:text-amber-300">
                      {operations.relief_shelters.occupancy ?? 'N/A'}
                    </div>
                  </div>
                  <div className="rounded bg-[var(--bg-surface)] p-1">
                    <div className="text-[var(--text-muted)]">Free Cap.</div>
                    <div className="font-mono-data font-bold text-emerald-700 dark:text-emerald-300">
                      {operations.relief_shelters.available_capacity ?? 'N/A'}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Resources Breakdown */}
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-2">
              <div className="flex items-center justify-between text-[11px] font-semibold text-[var(--text-secondary)]">
                <span className="flex items-center gap-1.5">
                  <Package className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
                  RESOURCES INVENTORY
                </span>
                <span className="text-[10px] text-amber-700 dark:text-amber-300">Human review required</span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-1.5 text-[10px]">
                {[
                  { key: 'rescue_boats', label: 'Rescue Boats' },
                  { key: 'ambulances', label: 'Ambulances' },
                  { key: 'emergency_vehicles', label: 'Emerg. Vehicles' },
                  { key: 'medical_supplies', label: 'Medical Kits' },
                  { key: 'food_and_water', label: 'Food & Water' },
                ].map((cat) => {
                  const b =
                    operations.resources.categories[
                      cat.key as keyof typeof operations.resources.categories
                    ];
                  const hasRecords = b && b.items_count > 0;
                  return (
                    <div key={cat.key} className="rounded bg-[var(--bg-surface)] p-1.5">
                      <div className="truncate text-[var(--text-muted)]">{cat.label}</div>
                      <div className="mt-0.5 font-mono-data text-xs font-bold text-[var(--text-primary)]">
                        {hasRecords ? `${b.remaining} free` : 'N/A'}
                      </div>
                      <div className="font-mono-data text-[9px] text-[var(--text-muted)]">
                        {hasRecords ? `${b.allocated}/${b.available} alloc` : 'Not logged'}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Last Reported Team Snapshots (Honest Non-GPS) */}
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-1 text-[10px]">
                <span className="flex items-center gap-1 font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                  <Ambulance className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
                  Team Last Reported Locations
                </span>
                <span className="text-[var(--text-muted)]">{operations.rescue_teams.gps_notice}</span>
              </div>

              {operations.rescue_teams.teams.length === 0 ? (
                <div className="text-[11px] text-[var(--text-muted)]">No rescue teams registered.</div>
              ) : (
                <div className="space-y-1">
                  {operations.rescue_teams.teams.map((t) => (
                    <div
                      key={t.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded bg-[var(--bg-surface)] px-2 py-1 text-[11px]"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="truncate font-medium text-[var(--text-primary)]">{t.name}</span>
                        <span className="rounded bg-[var(--bg-muted)] px-1.5 py-0.5 font-mono-data text-[9px] uppercase text-sky-700 dark:text-cyan-300">
                          {t.status}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-[10px] font-mono-data text-[var(--text-muted)]">
                        {t.last_reported_coords ? (
                          <button
                            type="button"
                            onClick={() => onFocusCoords?.(t.last_reported_coords!)}
                            className="flex items-center gap-1 text-sky-700 dark:text-cyan-300 hover:underline"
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
