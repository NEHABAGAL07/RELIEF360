import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bell,
  Flag,
  Navigation,
  Package,
  Plus,
  RefreshCw,
  Route as RouteIcon,
  Users,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import { ModuleHeader } from '../components/ui';

export const RescueOperationsPage: React.FC = () => {
  const { activeIncident, selectedFeature, featureLoading, clearFeature, refreshIncidents } =
    useIncident();

  const [tab, setTab] = useState<'routing' | 'missions' | 'field'>('routing');
  const [connectivity, setConnectivity] = useState<Record<string, any> | null>(null);
  const [settlements, setSettlements] = useState<Array<Record<string, any>>>([]);
  const [routes, setRoutes] = useState<Array<Record<string, any>>>([]);
  const [priorities, setPriorities] = useState<Array<Record<string, any>>>([]);
  const [missions, setMissions] = useState<Array<Record<string, any>>>([]);
  const [teams, setTeams] = useState<Array<Record<string, any>>>([]);
  const [fieldReports, setFieldReports] = useState<Array<Record<string, any>>>([]);
  const [notifications, setNotifications] = useState<Array<Record<string, any>>>([]);

  const [originId, setOriginId] = useState('');
  const [destId, setDestId] = useState('');
  const [notice, setNotice] = useState<string | null>(null);

  // Contextual Modal for Dispatching Missions & Submitting Field Confirmations
  const [missionModalOpen, setMissionModalOpen] = useState(false);
  const [newMissionTitle, setNewMissionTitle] = useState('');

  const [fieldModalOpen, setFieldModalOpen] = useState(false);
  const [reporterName, setReporterName] = useState('');
  const [reportType, setReportType] = useState('bridge_blocked');
  const [targetType, setTargetType] = useState('bridge');
  const [targetId, setTargetId] = useState('inf_demo_br_1');
  const [opStatus, setOpStatus] = useState('blocked');
  const [reportSummary, setReportSummary] = useState('');

  const loadAll = useCallback(async () => {
    if (!activeIncident) return;
    try {
      const [conn, stls, rtes, pris, msns, tms, frs, ntfs] = await Promise.all([
        apiClient.getConnectivity(activeIncident.id),
        apiClient.getImpactSettlements(activeIncident.id),
        apiClient.listRoutes(activeIncident.id),
        apiClient.listPriorities(activeIncident.id),
        apiClient.listMissions(activeIncident.id),
        apiClient.listTeams(activeIncident.id),
        apiClient.listFieldReports(activeIncident.id),
        apiClient.getNotifications(activeIncident.id),
      ]);
      setConnectivity(conn);
      setSettlements(stls);
      setRoutes(rtes);
      setPriorities(pris);
      setMissions(msns);
      setTeams(tms);
      setFieldReports(frs);
      setNotifications(ntfs);
      if (stls.length >= 2 && !stls.some((s) => s.id === originId)) {
        setOriginId(stls[0].id);
        setDestId(stls[1].id);
      }
    } catch {
      // Handled gracefully
    }
  }, [activeIncident, originId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleComputeRoute = async () => {
    if (!activeIncident || !originId || !destId) return;
    setNotice('Computing primary & alternate rescue routes...');
    try {
      const res = await apiClient.computeRoute(activeIncident.id, originId, destId);
      setNotice(
        `Primary: ${res.primary.status}${res.primary.distance_km ? ` (${res.primary.distance_km} km)` : ''} · Alternate: ${res.alternate.status}`
      );
      await loadAll();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Route computation failed.');
    }
  };

  const handleRecomputeGraph = async () => {
    if (!activeIncident) return;
    setNotice('Rebuilding road graph & recomputing connectivity + priorities...');
    try {
      await apiClient.recomputeConnectivity(activeIncident.id);
      await apiClient.computePriorities(activeIncident.id);
      await loadAll();
      setNotice('Connectivity & priority scores updated from latest road/bridge status.');
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Recomputation failed.');
    }
  };

  const handleFieldReportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeIncident) return;
    setNotice('Recording field report & triggering dynamic rerouting...');
    try {
      const res = await apiClient.submitFieldReport(activeIncident.id, {
        reporter_name: reporterName.trim(),
        report_type: reportType,
        target_feature_type: targetType || undefined,
        target_feature_id: targetId.trim() || undefined,
        operational_status: opStatus || undefined,
        summary: reportSummary.trim(),
      });
      setNotice(
        `Field confirmed! Updated ${res.updated_features.length} features; Isolated settlements: ${res.connectivity.isolated_settlements}; Affected missions rerouted: ${res.affected_missions.length}.`
      );
      setReportSummary('');
      setFieldModalOpen(false);
      await Promise.all([loadAll(), refreshIncidents()]);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Field report failed.');
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-[var(--bg-canvas)]">
      <ModuleHeader
        title="Rescue Operations"
        description="Coordinate feasible routes, isolated settlement priority, active missions, and field confirmations"
        icon={<RouteIcon className="h-4 w-4" />}
        badge={
          activeIncident ? (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          ) : undefined
        }
        actions={
          <>
            <Link
              to="/resources"
              className="flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--text-primary)]"
            >
              <Package className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Resources &amp; Teams ({teams.length})
            </Link>
            <button
              type="button"
              onClick={() => setFieldModalOpen(true)}
              disabled={!activeIncident}
              className="flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-primary)] hover:border-[var(--accent-action)] disabled:opacity-50"
            >
              <Flag className="h-3.5 w-3.5 text-[var(--accent-action)]" />
              Log Field Report
            </button>
            <button
              type="button"
              onClick={handleRecomputeGraph}
              disabled={!activeIncident}
              className="r360-btn-primary flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[11px] font-medium disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Recompute Routes
            </button>
          </>
        }
      />

      {/* Focused Task Strip + Inline Isolation Readout */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)]/60 px-4 py-2 text-xs shrink-0">
        <div className="flex items-center gap-1.5">
          {(
            [
              ['routing', 'Routes & Priority'],
              ['missions', `Active Missions (${missions.length})`],
              ['field', `Field Updates (${fieldReports.length})`],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`rounded-md px-3 py-1 text-[11px] font-medium transition-colors ${
                tab === id
                  ? 'bg-[var(--accent-surface)] text-[var(--accent-text)] ring-1 ring-inset ring-[var(--accent-primary)]/30'
                  : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {activeIncident && (
          <div className="flex items-center gap-4 font-mono-data text-[11px] text-[var(--text-secondary)]">
            <span>
              Isolated:{' '}
              <strong className="text-[var(--status-critical-text)]">
                {connectivity?.isolated_settlements ?? 'N/A'} /{' '}
                {connectivity?.total_settlements ?? settlements.length}
              </strong>
            </span>
            <span>
              Missions: <strong className="text-[var(--accent-text)]">{missions.length}</strong>
            </span>
          </div>
        )}
      </div>

      {/* Main Split: Tactical Route/Mission Workspace + Live Map */}
      <div className="relative flex flex-1 flex-col overflow-hidden md:flex-row">
        <div className="w-full max-h-[50%] shrink-0 overflow-y-auto border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4 text-xs space-y-4 md:max-h-none md:w-[420px] lg:w-[480px] md:border-b-0 md:border-r">
          {notice && <div className="r360-badge-info rounded-lg p-2.5 text-[11px]">{notice}</div>}

          {notifications.length > 0 && (
            <div className="r360-badge-warning rounded-lg p-3 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-[11px]">
                <Bell className="h-3.5 w-3.5 text-[var(--status-warning-text)]" />
                Operational Alerts &amp; Reroutes ({notifications.length})
              </div>
              {notifications.slice(0, 2).map((n) => (
                <div key={n.id} className="text-[11px] text-[var(--text-primary)]">
                  <strong>{n.title}:</strong> {n.message}
                </div>
              ))}
            </div>
          )}

          {!activeIncident ? (
            <EmptyOrUnavailableState
              title="No Incident Selected"
              description="Select an incident to inspect corridor accessibility, compute rescue routes, and manage missions."
            />
          ) : tab === 'routing' ? (
            <div className="space-y-5">
              {/* Route Calculator */}
              <div className="r360-panel rounded-xl p-3.5 space-y-2.5">
                <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                  <Navigation className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                  Route Feasibility Check
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <select
                    aria-label="Origin settlement"
                    value={originId}
                    onChange={(e) => setOriginId(e.target.value)}
                    className="r360-input rounded-md px-2 py-1.5 text-xs"
                  >
                    {settlements.map((s) => (
                      <option key={s.id} value={s.id}>
                        From: {s.name}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Destination settlement"
                    value={destId}
                    onChange={(e) => setDestId(e.target.value)}
                    className="r360-input rounded-md px-2 py-1.5 text-xs"
                  >
                    {settlements.map((s) => (
                      <option key={s.id} value={s.id}>
                        To: {s.name}
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="button"
                  onClick={handleComputeRoute}
                  className="r360-btn-primary w-full rounded-md py-1.5 font-medium"
                >
                  Calculate Feasible Routes
                </button>
              </div>

              {/* Computed Routes */}
              <div className="space-y-2">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Corridor Status ({routes.length})
                </div>
                {routes.length === 0 ? (
                  <div className="r360-surface rounded-lg p-3 text-[11px] text-[var(--text-muted)]">
                    Select origin and destination above to evaluate primary and alternate corridors.
                  </div>
                ) : (
                  routes.map((r) => (
                    <div key={r.id} className="r360-panel rounded-lg p-3 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-[var(--text-primary)]">
                          {r.origin_name} → {r.destination_name}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                            r.status === 'feasible' ? 'r360-badge-resolved' : 'r360-badge-critical'
                          }`}
                        >
                          {r.route_kind} · {r.status.replace(/_/g, ' ')}
                        </span>
                      </div>
                      <div className="font-mono-data text-[11px] text-[var(--text-secondary)]">
                        {r.status === 'feasible'
                          ? `${r.distance_km ?? '?'} km · ${r.estimated_time_min ?? 'Time unavailable'} min`
                          : 'No road route available'}
                      </div>
                      {r.assumptions && (
                        <div className="text-[10px] text-[var(--text-muted)]">{r.assumptions}</div>
                      )}
                    </div>
                  ))
                )}
              </div>

              {/* Priority Settlements */}
              <div className="space-y-2">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Settlement Priority Queue ({priorities.length})
                </div>
                {priorities.map((p) => (
                  <div key={p.id || p.settlement_id} className="r360-panel rounded-lg p-3 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[var(--text-primary)]">
                        #{p.rank} {p.settlement_name}
                      </span>
                      <span className="font-mono-data text-sm font-bold text-[var(--status-warning-text)]">
                        {p.total_score}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5 text-[10px] text-[var(--text-secondary)]">
                      {Object.entries(p.factor_breakdown || {}).map(([k, v]) => (
                        <span
                          key={k}
                          className="rounded bg-[var(--bg-surface)] px-2 py-0.5"
                        >
                          {k.replace(/_/g, ' ')}:{' '}
                          <strong className="font-mono-data text-[var(--accent-text)]">+{String(v)}</strong>
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : tab === 'missions' ? (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Active Missions ({missions.length})
                </span>
                <button
                  type="button"
                  onClick={() => setMissionModalOpen(true)}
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
                        onChange={async (e) => {
                          try {
                            await apiClient.updateMission(activeIncident.id, m.id, {
                              status: e.target.value,
                            });
                            setNotice(`Mission updated -> ${e.target.value}.`);
                            await loadAll();
                          } catch (err) {
                            setNotice(
                              err instanceof Error ? err.message : 'Mission update failed.'
                            );
                          }
                        }}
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
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  <Users className="h-3.5 w-3.5" />
                  Field Confirmations ({fieldReports.length})
                </div>
                <button
                  type="button"
                  onClick={() => setFieldModalOpen(true)}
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
                        <span className="font-medium text-[var(--text-primary)]">
                          {fr.reporter_name}
                        </span>
                        <ProvenanceBadge isDemo={fr.is_demo} dataRole={fr.data_role} />
                      </div>
                      <div className="text-[var(--text-secondary)]">{fr.summary}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Live Route & Connectivity Map */}
        <div className="relative min-h-[260px] flex-1 overflow-hidden md:h-full">
          <Relief360Map heightClass="h-full" />
        </div>

        {(selectedFeature || featureLoading) && (
          <div className="absolute inset-y-0 right-0 z-30 h-full w-full shrink-0 sm:w-80 md:static">
            <FeatureDetailPanel
              feature={selectedFeature}
              loading={featureLoading}
              onClose={clearFeature}
            />
          </div>
        )}
      </div>

      {/* Dispatch Mission Modal */}
      {missionModalOpen && activeIncident && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Dispatch Rescue Mission"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!newMissionTitle.trim()) return;
              try {
                await apiClient.createMission(activeIncident.id, {
                  title: newMissionTitle.trim(),
                  priority_level: 'high',
                  assigned_team_id: teams[0]?.id || undefined,
                  target_settlement_id: priorities[0]?.settlement_id || undefined,
                });
                setNewMissionTitle('');
                setMissionModalOpen(false);
                setNotice('Rescue mission dispatched.');
                await loadAll();
              } catch (err) {
                setNotice(err instanceof Error ? err.message : 'Mission creation failed.');
              }
            }}
            className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">Dispatch Rescue Mission</h2>
              <button type="button" onClick={() => setMissionModalOpen(false)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-[var(--text-secondary)]">Mission Objective</label>
              <input
                required
                value={newMissionTitle}
                onChange={(e) => setNewMissionTitle(e.target.value)}
                placeholder="e.g., Evacuate stranded families at Mayong Char"
                className="r360-input w-full rounded-md px-2.5 py-1.5"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setMissionModalOpen(false)}
                className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)]"
              >
                Cancel
              </button>
              <button type="submit" className="r360-btn-primary rounded-md px-3.5 py-1.5 font-medium">
                Dispatch
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Field Confirmation Modal */}
      {fieldModalOpen && activeIncident && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Submit Field Confirmation"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
        >
          <form
            onSubmit={handleFieldReportSubmit}
            className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
              <h2 className="flex items-center gap-1.5 text-sm font-semibold text-[var(--text-primary)]">
                <Flag className="h-4 w-4 text-[var(--accent-action)]" />
                Log Confirmed Field Report
              </h2>
              <button type="button" onClick={() => setFieldModalOpen(false)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>

            <input
              required
              value={reporterName}
              onChange={(e) => setReporterName(e.target.value)}
              placeholder="Reporter / Team Callsign (e.g. NDRF Unit 2)"
              className="r360-input w-full rounded-md px-2.5 py-1.5"
            />

            <div className="grid grid-cols-2 gap-2">
              <select
                value={reportType}
                onChange={(e) => setReportType(e.target.value)}
                className="r360-input rounded-md px-2 py-1.5"
              >
                <option value="bridge_blocked">Bridge Blocked/Destroyed</option>
                <option value="road_blocked">Road Blocked</option>
                <option value="building_damage">Building Damage</option>
                <option value="rescue_needed">Urgent Rescue Needed</option>
              </select>
              <select
                value={opStatus}
                onChange={(e) => setOpStatus(e.target.value)}
                className="r360-input rounded-md px-2 py-1.5"
              >
                <option value="blocked">Status: Blocked</option>
                <option value="destroyed">Status: Destroyed</option>
                <option value="open">Status: Reopened</option>
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <select
                value={targetType}
                onChange={(e) => setTargetType(e.target.value)}
                className="r360-input rounded-md px-2 py-1.5"
              >
                <option value="bridge">Target: Bridge</option>
                <option value="road">Target: Road Segment</option>
                <option value="building">Target: Building</option>
              </select>
              <input
                value={targetId}
                onChange={(e) => setTargetId(e.target.value)}
                placeholder="Feature ID (optional)"
                className="r360-input rounded-md px-2.5 py-1.5 font-mono-data"
              />
            </div>

            <textarea
              required
              rows={3}
              value={reportSummary}
              onChange={(e) => setReportSummary(e.target.value)}
              placeholder="Observed field condition..."
              className="r360-input w-full rounded-md px-2.5 py-1.5"
            />

            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setFieldModalOpen(false)}
                className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)]"
              >
                Cancel
              </button>
              <button type="submit" className="r360-btn-action rounded-md px-3.5 py-1.5 font-semibold">
                Confirm &amp; Reroute
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
