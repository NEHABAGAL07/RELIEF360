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
      className="flex h-[420px] flex-col rounded border border-[#1d3250] bg-[#0b1526]/90 backdrop-blur-sm overflow-hidden"
    >
      <div className="flex items-center justify-between border-b border-[#1d3250] px-3 py-2">
        <div className="flex items-center gap-2">
          <Shield className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-white">
            Emergency Operations Status
          </h2>
          {operations?.has_demo_data && <ProvenanceBadge isDemo />}
        </div>
        <button
          type="button"
          onClick={onRefresh}
          aria-label="Refresh operations status"
          className="rounded border border-[#1d3250] bg-[#101e34] p-1 text-slate-300 hover:text-white"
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
          <div className="text-slate-400">Loading operational readiness telemetry...</div>
        )}

        {!error && operations && (
          <>
            {/* Top 4 Readiness Blocks */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {/* Rescue Teams */}
              <div className="rounded border border-[#1d3250] bg-[#0e192b] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-semibold text-cyan-300">
                  <span className="flex items-center gap-1.5">
                    <Shield className="h-3.5 w-3.5" /> RESCUE TEAMS
                  </span>
                  <span className="font-mono text-white">
                    {operations.rescue_teams.total_registered}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1 text-center text-[10px]">
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Available</div>
                    <div className="font-mono font-bold text-emerald-300">
                      {operations.rescue_teams.available}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Deployed</div>
                    <div className="font-mono font-bold text-cyan-300">
                      {operations.rescue_teams.deployed}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Unavail.</div>
                    <div className="font-mono font-bold text-slate-300">
                      {operations.rescue_teams.unavailable}
                    </div>
                  </div>
                </div>
              </div>

              {/* Rescue Requests */}
              <div className="rounded border border-[#1d3250] bg-[#0e192b] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-semibold text-amber-300">
                  <span className="flex items-center gap-1.5">
                    <ClipboardList className="h-3.5 w-3.5" /> RESCUE REQUESTS
                  </span>
                  <span className="font-mono text-white">
                    {operations.rescue_requests.total}
                  </span>
                </div>
                <div className="grid grid-cols-4 gap-1 text-center text-[10px]">
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Pending</div>
                    <div className="font-mono font-bold text-amber-300">
                      {operations.rescue_requests.pending}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">High Pri</div>
                    <div className="font-mono font-bold text-red-400">
                      {operations.rescue_requests.high_priority}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Assigned</div>
                    <div className="font-mono font-bold text-cyan-300">
                      {operations.rescue_requests.assigned}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Done</div>
                    <div className="font-mono font-bold text-emerald-300">
                      {operations.rescue_requests.completed}
                    </div>
                  </div>
                </div>
              </div>

              {/* Hospitals */}
              <div className="rounded border border-[#1d3250] bg-[#0e192b] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-semibold text-emerald-300">
                  <span className="flex items-center gap-1.5">
                    <Building2 className="h-3.5 w-3.5" /> HOSPITALS
                  </span>
                  <span className="font-mono text-white">{operations.hospitals.total}</span>
                </div>
                <div className="grid grid-cols-3 gap-1 text-center text-[10px]">
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Operational</div>
                    <div className="font-mono font-bold text-emerald-300">
                      {operations.hospitals.operational}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Unavail.</div>
                    <div className="font-mono font-bold text-red-400">
                      {operations.hospitals.reported_unavailable}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Capacity</div>
                    <div className="font-mono font-bold text-slate-200">
                      {operations.hospitals.capacity_total ?? 'N/A'}
                    </div>
                  </div>
                </div>
              </div>

              {/* Relief Shelters */}
              <div className="rounded border border-[#1d3250] bg-[#0e192b] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-semibold text-teal-300">
                  <span className="flex items-center gap-1.5">
                    <Home className="h-3.5 w-3.5" /> RELIEF SHELTERS
                  </span>
                  <span className="font-mono text-white">
                    {operations.relief_shelters.active_shelters} active
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1 text-center text-[10px]">
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Capacity</div>
                    <div className="font-mono font-bold text-slate-200">
                      {operations.relief_shelters.total_capacity ?? 'N/A'}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Occupancy</div>
                    <div className="font-mono font-bold text-amber-300">
                      {operations.relief_shelters.occupancy ?? 'N/A'}
                    </div>
                  </div>
                  <div className="rounded bg-[#091220] p-1">
                    <div className="text-slate-400">Free Cap.</div>
                    <div className="font-mono font-bold text-emerald-300">
                      {operations.relief_shelters.available_capacity ?? 'N/A'}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Resources Breakdown */}
            <div className="rounded border border-[#1d3250] bg-[#0e192b] p-2.5 space-y-2">
              <div className="flex items-center justify-between text-[11px] font-semibold text-slate-200">
                <span className="flex items-center gap-1.5">
                  <Package className="h-3.5 w-3.5 text-cyan-400" />
                  RESOURCES INVENTORY
                </span>
                <span className="text-[10px] text-amber-300">Human review required</span>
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
                    <div key={cat.key} className="rounded bg-[#091220] p-1.5">
                      <div className="truncate text-slate-400">{cat.label}</div>
                      <div className="mt-0.5 font-mono text-xs font-bold text-slate-100">
                        {hasRecords ? `${b.remaining} free` : 'N/A'}
                      </div>
                      <div className="font-mono text-[9px] text-slate-500">
                        {hasRecords ? `${b.allocated}/${b.available} alloc` : 'Not logged'}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Last Reported Team Snapshots (Honest Non-GPS) */}
            <div className="rounded border border-[#1d3250] bg-[#0e192b] p-2.5 space-y-1.5">
              <div className="flex items-center justify-between text-[10px]">
                <span className="flex items-center gap-1 font-semibold uppercase tracking-wider text-slate-300">
                  <Ambulance className="h-3.5 w-3.5 text-cyan-400" />
                  Team Last Reported Locations
                </span>
                <span className="text-slate-400">{operations.rescue_teams.gps_notice}</span>
              </div>

              {operations.rescue_teams.teams.length === 0 ? (
                <div className="text-[11px] text-slate-400">No rescue teams registered.</div>
              ) : (
                <div className="space-y-1">
                  {operations.rescue_teams.teams.map((t) => (
                    <div
                      key={t.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded bg-[#091220] px-2 py-1 text-[11px]"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="truncate font-medium text-slate-100">{t.name}</span>
                        <span className="rounded bg-[#132542] px-1.5 py-0.5 font-mono text-[9px] uppercase text-cyan-300">
                          {t.status}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-[10px] font-mono text-slate-400">
                        {t.last_reported_coords ? (
                          <button
                            type="button"
                            onClick={() => onFocusCoords?.(t.last_reported_coords!)}
                            className="flex items-center gap-1 text-cyan-300 hover:underline"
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
