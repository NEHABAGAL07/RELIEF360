import React, { useCallback, useEffect, useState } from 'react';
import { Bell, Flag, Navigation, RefreshCw, Route as RouteIcon, ShieldCheck, Users } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';

export const RescueOperationsPage: React.FC = () => {
  const { activeIncident, selectedFeature, featureLoading, clearFeature, refreshIncidents } =
    useIncident();

  const [tab, setTab] = useState<'routes' | 'priority' | 'resources' | 'teams' | 'field'>('routes');
  const [newTeamName, setNewTeamName] = useState('');
  const [newTeamType, setNewTeamType] = useState('NDRF/SDRF');
  const [newMissionTitle, setNewMissionTitle] = useState('');
  const [newResourceType, setNewResourceType] = useState('Rescue Boats');
  const [newResourceQty, setNewResourceQty] = useState('4');
  const [newResourceLoc, setNewResourceLoc] = useState('Forward Staging Base');
  const [connectivity, setConnectivity] = useState<Record<string, any> | null>(null);
  const [settlements, setSettlements] = useState<Array<Record<string, any>>>([]);
  const [routes, setRoutes] = useState<Array<Record<string, any>>>([]);
  const [priorities, setPriorities] = useState<Array<Record<string, any>>>([]);
  const [resources, setResources] = useState<Array<Record<string, any>>>([]);
  const [recommendations, setRecommendations] = useState<Record<string, any> | null>(null);
  const [missions, setMissions] = useState<Array<Record<string, any>>>([]);
  const [teams, setTeams] = useState<Array<Record<string, any>>>([]);
  const [fieldReports, setFieldReports] = useState<Array<Record<string, any>>>([]);
  const [notifications, setNotifications] = useState<Array<Record<string, any>>>([]);

  const [originId, setOriginId] = useState('');
  const [destId, setDestId] = useState('');
  const [notice, setNotice] = useState<string | null>(null);

  // Field report form state (mobile-friendly)
  const [reporterName, setReporterName] = useState('');
  const [reportType, setReportType] = useState('bridge_blocked');
  const [targetType, setTargetType] = useState('bridge');
  const [targetId, setTargetId] = useState('inf_demo_br_1');
  const [opStatus, setOpStatus] = useState('blocked');
  const [reportSummary, setReportSummary] = useState('');

  const loadAll = useCallback(async () => {
    if (!activeIncident) return;
    try {
      const [conn, stls, rtes, pris, ress, recs, msns, tms, frs, ntfs] = await Promise.all([
        apiClient.getConnectivity(activeIncident.id),
        apiClient.getImpactSettlements(activeIncident.id),
        apiClient.listRoutes(activeIncident.id),
        apiClient.listPriorities(activeIncident.id),
        apiClient.listResources(activeIncident.id),
        apiClient.getResourceRecommendations(activeIncident.id),
        apiClient.listMissions(activeIncident.id),
        apiClient.listTeams(activeIncident.id),
        apiClient.listFieldReports(activeIncident.id),
        apiClient.getNotifications(activeIncident.id),
      ]);
      setConnectivity(conn);
      setSettlements(stls);
      setRoutes(rtes);
      setPriorities(pris);
      setResources(ress);
      setRecommendations(recs);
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
      setNotice('Connectivity & priority scores updated from latest operational road/bridge status.');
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
      await Promise.all([loadAll(), refreshIncidents()]);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Field report failed.');
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-4 py-2 text-xs">
        <div className="flex items-center gap-2">
          <RouteIcon className="h-4 w-4 text-sky-600 dark:text-cyan-400" />
          <h1 className="text-sm font-semibold text-[var(--text-primary)]">Rescue Operations</h1>
          {activeIncident && (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {(['routes', 'priority', 'resources', 'teams', 'field'] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`rounded-md border px-2.5 py-1 text-[11px] font-medium capitalize transition-colors ${
                tab === t
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-primary)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              }`}
            >
              {t === 'field' ? 'Field Team & Reports' : t === 'teams' ? 'Teams & Missions' : t}
            </button>
          ))}
          <button
            type="button"
            onClick={handleRecomputeGraph}
            disabled={!activeIncident}
            className="flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]"
          >
            <RefreshCw className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
            Recompute Graph
          </button>
        </div>
      </div>

      <div className="relative flex flex-1 flex-col md:flex-row overflow-hidden">
        {/* Left Operations Panel (Mobile-First Responsive Width) */}
        <div className="w-full md:w-[360px] lg:w-[440px] xl:w-[500px] max-h-[48%] md:max-h-none shrink-0 overflow-y-auto border-b md:border-b-0 md:border-r border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs space-y-3">
          {notice && (
            <div className="rounded border border-sky-300 dark:border-cyan-500/40 bg-sky-50 dark:bg-cyan-950/30 p-2 text-[11px] text-sky-900 dark:text-cyan-100">
              {notice}
            </div>
          )}

          {notifications.length > 0 && (
            <div className="rounded border border-amber-300 dark:border-amber-500/40 bg-amber-50/80 dark:bg-amber-950/25 p-2 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-amber-800 dark:text-amber-200 text-[11px]">
                <Bell className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                Operational Alerts &amp; Reroutes ({notifications.length})
              </div>
              {notifications.slice(0, 2).map((n) => (
                <div key={n.id} className="text-[11px] text-amber-900 dark:text-amber-100/90">
                  <strong>{n.title}:</strong> {n.message}
                </div>
              ))}
            </div>
          )}

          {!activeIncident ? (
            <EmptyOrUnavailableState
              title="No Incident Selected"
              description="Select an incident to inspect connectivity, routing, and rescue priorities."
            />
          ) : (
            <>
              {/* Connectivity KPI Bar */}
              <div className="grid grid-cols-1 min-[360px]:grid-cols-3 gap-2">
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                  <div className="text-[10px] text-[var(--text-muted)] uppercase">Isolated</div>
                  <div className="font-mono-data text-sm font-semibold text-red-600 dark:text-red-400">
                    {connectivity?.isolated_settlements ?? 'Not analyzed'} /{' '}
                    {connectivity?.total_settlements ?? settlements.length}
                  </div>
                </div>
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                  <div className="text-[10px] text-[var(--text-muted)] uppercase">Active Missions</div>
                  <div className="font-mono-data text-sm font-semibold text-sky-700 dark:text-cyan-300">
                    {missions.length}
                  </div>
                </div>
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                  <div className="text-[10px] text-[var(--text-muted)] uppercase">Rescue Teams</div>
                  <div className="font-mono-data text-sm font-semibold text-emerald-700 dark:text-emerald-300">
                    {teams.length}
                  </div>
                </div>
              </div>

              {tab === 'routes' && (
                <div className="space-y-3">
                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-2">
                    <div className="flex items-center gap-1.5 font-semibold text-[var(--text-secondary)]">
                      <Navigation className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
                      Compute Primary &amp; Alternate Route
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <select
                        aria-label="Origin settlement"
                        value={originId}
                        onChange={(e) => setOriginId(e.target.value)}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-xs text-[var(--text-primary)]"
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
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-xs text-[var(--text-primary)]"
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
                      className="w-full rounded bg-cyan-600 py-1.5 font-medium text-white hover:bg-cyan-500"
                    >
                      Calculate Feasible Routes
                    </button>
                  </div>

                  <div className="space-y-2">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      Computed Rescue Routes ({routes.length})
                    </div>
                    {routes.map((r) => (
                      <div
                        key={r.id}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] p-2.5 space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-[var(--text-primary)]">
                            {r.origin_name} → {r.destination_name}
                          </span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                              r.status === 'feasible'
                                ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                                : 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'
                            }`}
                          >
                            {r.route_kind} · {r.status.replace(/_/g, ' ')}
                          </span>
                        </div>
                        <div className="text-[11px] text-[var(--text-secondary)] font-mono-data">
                          {r.status === 'feasible'
                            ? `${r.distance_km ?? '?'} km · ${r.estimated_time_min ?? 'Time unavailable'} min`
                            : 'No route available'}
                        </div>
                        {r.assumptions && (
                          <div className="text-[10px] text-[var(--text-muted)]">{r.assumptions}</div>
                        )}
                      </div>
                    ))}
                  </div>

                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      Missions ({missions.length})
                    </div>
                    {missions.map((m) => (
                      <div
                        key={m.id}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] p-2 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium text-[var(--text-primary)]">{m.title}</div>
                          <div className="text-[10px] text-[var(--text-muted)]">{m.notes}</div>
                        </div>
                        <span
                          className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-mono-data uppercase ${
                            m.route_status === 'no_route_available'
                              ? 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'
                              : m.route_status === 'rerouted'
                              ? 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
                              : 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                          }`}
                        >
                          {m.route_status}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {tab === 'priority' && (
                <div className="space-y-2">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Explainable Settlement Rescue Priority
                  </div>
                  {priorities.map((p) => (
                    <div
                      key={p.id || p.settlement_id}
                      className="rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] p-2.5 space-y-1.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-[var(--text-primary)]">
                          #{p.rank} {p.settlement_name}
                        </span>
                        <span className="font-mono-data text-sm font-bold text-amber-700 dark:text-amber-300">
                          {p.total_score}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-1 text-[10px] text-[var(--text-secondary)]">
                        {Object.entries(p.factor_breakdown || {}).map(([k, v]) => (
                          <div key={k} className="flex justify-between rounded bg-[var(--bg-surface)] px-2 py-1">
                            <span>{k.replace(/_/g, ' ')}</span>
                            <span className="font-mono-data text-sky-700 dark:text-cyan-300">+{String(v)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {tab === 'resources' && (
                <div className="space-y-3">
                  <div className="rounded border border-amber-300 dark:border-amber-500/40 bg-amber-50/80 dark:bg-amber-950/25 p-2 text-[11px] text-amber-800 dark:text-amber-200 flex items-start gap-2">
                    <ShieldCheck className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400 mt-0.5" />
                    <span>
                      {recommendations?.advisory_label ||
                        'DECISION SUPPORT ONLY — Resource counts & allocations require human review.'}
                    </span>
                  </div>

                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      if (!activeIncident || !newResourceType.trim()) return;
                      try {
                        await apiClient.createResource(activeIncident.id, {
                          resource_type: newResourceType.trim(),
                          unit: 'units',
                          available_quantity: Math.max(0, Number(newResourceQty) || 1),
                          location_name: newResourceLoc.trim() || 'Forward Base',
                        });
                        setNotice(`Resource stock registered: ${newResourceType.trim()}.`);
                        await loadAll();
                      } catch (err) {
                        setNotice(err instanceof Error ? err.message : 'Failed to register resource.');
                      }
                    }}
                    className="r360-surface grid grid-cols-1 sm:grid-cols-3 gap-1.5 rounded-lg p-2"
                  >
                    <input
                      value={newResourceType}
                      onChange={(e) => setNewResourceType(e.target.value)}
                      placeholder="Resource type"
                      className="r360-input rounded px-2 py-1 text-[11px]"
                    />
                    <input
                      type="number"
                      min={1}
                      value={newResourceQty}
                      onChange={(e) => setNewResourceQty(e.target.value)}
                      placeholder="Qty"
                      className="r360-input rounded px-2 py-1 font-mono-data text-[11px]"
                    />
                    <button
                      type="submit"
                      className="rounded bg-[var(--accent-primary)] px-2 py-1 text-[11px] font-medium text-white hover:opacity-90"
                    >
                      + Add Stock
                    </button>
                    <input
                      value={newResourceLoc}
                      onChange={(e) => setNewResourceLoc(e.target.value)}
                      placeholder="Depot / staging location"
                      className="r360-input sm:col-span-3 rounded px-2 py-1 text-[11px]"
                    />
                  </form>

                  <div className="space-y-1.5">
                    {resources.map((res) => (
                      <div
                        key={res.id}
                        className="r360-panel rounded-lg p-2.5 flex items-center justify-between gap-2"
                      >
                        <div>
                          <div className="font-medium text-[var(--text-primary)]">{res.resource_type}</div>
                          <div className="text-[10px] text-[var(--text-muted)]">{res.location_name}</div>
                        </div>
                        <div className="flex items-center gap-2">
                          <div className="text-right font-mono-data">
                            <div className="text-emerald-700 dark:text-emerald-300">
                              {res.remaining_quantity} {res.unit} free
                            </div>
                            <div className="text-[10px] text-[var(--text-muted)]">
                              {res.allocated_quantity}/{res.available_quantity} allocated
                            </div>
                          </div>
                          {res.remaining_quantity > 0 && activeIncident && (
                            <button
                              type="button"
                              onClick={async () => {
                                try {
                                  await apiClient.allocateResource(activeIncident.id, {
                                    resource_id: res.id,
                                    quantity: 1,
                                    target_settlement_id: priorities[0]?.settlement_id || undefined,
                                    notes: 'Operator dispatch allocation',
                                  });
                                  setNotice(`Allocated 1 ${res.unit} of ${res.resource_type}.`);
                                  await loadAll();
                                } catch (err) {
                                  setNotice(err instanceof Error ? err.message : 'Allocation failed.');
                                }
                              }}
                              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[10px] font-medium text-[var(--accent-primary)] hover:border-[var(--accent-primary)]"
                            >
                              Allocate 1
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>

                  {(recommendations?.recommendations?.length ?? 0) > 0 && (
                    <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                        Suggested Allocation Plan
                      </div>
                      {recommendations!.recommendations.map((rec: Record<string, any>) => (
                        <div key={rec.settlement_id} className="border-b border-[var(--border-subtle)] pb-1 last:border-0">
                          <div className="font-medium text-[var(--text-secondary)]">
                            #{rec.priority_rank} {rec.settlement_name}
                          </div>
                          <div className="text-[11px] text-sky-700 dark:text-cyan-300">
                            {(rec.suggested_resources || []).join(' · ')}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {tab === 'teams' && (
                <div className="space-y-3">
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      if (!activeIncident || !newTeamName.trim()) return;
                      try {
                        await apiClient.createTeam(activeIncident.id, {
                          name: newTeamName.trim(),
                          team_type: newTeamType,
                        });
                        setNewTeamName('');
                        setNotice('Rescue team registered.');
                        await loadAll();
                      } catch (err) {
                        setNotice(err instanceof Error ? err.message : 'Team creation failed.');
                      }
                    }}
                    className="r360-surface flex flex-wrap gap-1.5 rounded-lg p-2 sm:flex-nowrap"
                  >
                    <input
                      value={newTeamName}
                      onChange={(e) => setNewTeamName(e.target.value)}
                      placeholder="New rescue unit name (e.g. NDRF Unit 4)"
                      className="r360-input min-w-[140px] flex-1 rounded px-2 py-1 text-[11px]"
                    />
                    <select
                      value={newTeamType}
                      onChange={(e) => setNewTeamType(e.target.value)}
                      className="r360-input rounded px-2 py-1 text-[11px]"
                    >
                      <option value="NDRF/SDRF">NDRF/SDRF</option>
                      <option value="Medical">Medical</option>
                      <option value="Boat Rescue">Boat Rescue</option>
                      <option value="Engineering">Engineering</option>
                    </select>
                    <button
                      type="submit"
                      className="rounded bg-[var(--accent-primary)] px-2.5 py-1 text-[11px] font-medium text-white hover:opacity-90"
                    >
                      + Team
                    </button>
                  </form>

                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      Rescue Teams ({teams.length})
                    </div>
                    {teams.map((tm) => (
                      <div
                        key={tm.id}
                        className="r360-panel flex items-center justify-between gap-2 rounded-lg p-2.5"
                      >
                        <div>
                          <div className="font-medium text-[var(--text-primary)]">{tm.name}</div>
                          <div className="text-[10px] text-[var(--text-muted)]">
                            {tm.team_type} · Status:{' '}
                            <span className="font-mono-data uppercase text-[var(--accent-primary)]">
                              {tm.status}
                            </span>
                          </div>
                        </div>
                        {activeIncident && (
                          <select
                            aria-label={`Status for ${tm.name}`}
                            value={tm.status}
                            onChange={async (e) => {
                              try {
                                await apiClient.updateTeam(activeIncident.id, tm.id, {
                                  status: e.target.value,
                                });
                                setNotice(`Updated ${tm.name} -> ${e.target.value}.`);
                                await loadAll();
                              } catch (err) {
                                setNotice(err instanceof Error ? err.message : 'Status update failed.');
                              }
                            }}
                            className="r360-input rounded px-2 py-1 text-[11px]"
                          >
                            <option value="available">available</option>
                            <option value="en_route">en_route</option>
                            <option value="deployed">deployed</option>
                            <option value="returning">returning</option>
                            <option value="offline">offline</option>
                          </select>
                        )}
                      </div>
                    ))}
                  </div>

                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      if (!activeIncident || !newMissionTitle.trim()) return;
                      try {
                        await apiClient.createMission(activeIncident.id, {
                          title: newMissionTitle.trim(),
                          priority_level: 'high',
                          assigned_team_id: teams[0]?.id || undefined,
                          target_settlement_id: priorities[0]?.settlement_id || undefined,
                        });
                        setNewMissionTitle('');
                        setNotice('Rescue mission dispatched.');
                        await loadAll();
                      } catch (err) {
                        setNotice(err instanceof Error ? err.message : 'Mission creation failed.');
                      }
                    }}
                    className="r360-surface flex flex-wrap gap-1.5 rounded-lg p-2 sm:flex-nowrap"
                  >
                    <input
                      value={newMissionTitle}
                      onChange={(e) => setNewMissionTitle(e.target.value)}
                      placeholder="New rescue mission objective..."
                      className="r360-input min-w-[150px] flex-1 rounded px-2 py-1 text-[11px]"
                    />
                    <button
                      type="submit"
                      className="rounded bg-[var(--accent-primary)] px-2.5 py-1 text-[11px] font-medium text-white hover:opacity-90"
                    >
                      + Mission
                    </button>
                  </form>

                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      Missions ({missions.length})
                    </div>
                    {missions.map((m) => (
                      <div
                        key={m.id}
                        className="r360-panel flex items-center justify-between gap-2 rounded-lg p-2.5"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium text-[var(--text-primary)]">{m.title}</div>
                          <div className="text-[10px] text-[var(--text-muted)]">
                            {m.priority_level} · {m.route_status}
                          </div>
                        </div>
                        {activeIncident && (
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
                                setNotice(err instanceof Error ? err.message : 'Mission update failed.');
                              }
                            }}
                            className="r360-input shrink-0 rounded px-2 py-1 text-[11px]"
                          >
                            <option value="planned">planned</option>
                            <option value="dispatched">dispatched</option>
                            <option value="active">active</option>
                            <option value="rerouted">rerouted</option>
                            <option value="completed">completed</option>
                            <option value="cancelled">cancelled</option>
                          </select>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {tab === 'field' && (
                <div className="space-y-3">
                  <form
                    onSubmit={handleFieldReportSubmit}
                    className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2.5"
                  >
                    <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                      <Flag className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                      Submit Confirmed Field Report (Triggers Dynamic Reroute)
                    </div>

                    <input
                      required
                      value={reporterName}
                      onChange={(e) => setReporterName(e.target.value)}
                      placeholder="Reporter / Team Callsign (e.g. NDRF Unit 2)"
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[var(--text-primary)]"
                    />

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <select
                        value={reportType}
                        onChange={(e) => setReportType(e.target.value)}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-[var(--text-primary)]"
                      >
                        <option value="bridge_blocked">Bridge Blocked/Destroyed</option>
                        <option value="road_blocked">Road Blocked</option>
                        <option value="building_damage">Building Damage</option>
                        <option value="rescue_needed">Urgent Rescue Needed</option>
                      </select>
                      <select
                        value={opStatus}
                        onChange={(e) => setOpStatus(e.target.value)}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-[var(--text-primary)]"
                      >
                        <option value="blocked">Status: Blocked</option>
                        <option value="destroyed">Status: Destroyed</option>
                        <option value="open">Status: Reopened</option>
                      </select>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <select
                        value={targetType}
                        onChange={(e) => setTargetType(e.target.value)}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-[var(--text-primary)]"
                      >
                        <option value="bridge">Target: Bridge</option>
                        <option value="road">Target: Road Segment</option>
                        <option value="building">Target: Building</option>
                      </select>
                      <input
                        value={targetId}
                        onChange={(e) => setTargetId(e.target.value)}
                        placeholder="Target feature ID (optional)"
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[var(--text-primary)] font-mono-data"
                      />
                    </div>

                    <textarea
                      required
                      rows={2}
                      value={reportSummary}
                      onChange={(e) => setReportSummary(e.target.value)}
                      placeholder="Observed field condition..."
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[var(--text-primary)]"
                    />

                    <button
                      type="submit"
                      className="w-full rounded bg-amber-600 py-1.5 font-semibold text-white hover:bg-amber-500"
                    >
                      Submit Field Confirmation &amp; Reroute
                    </button>
                  </form>

                  <div className="space-y-1.5">
                    <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      <Users className="h-3.5 w-3.5" />
                      Confirmed Field Reports ({fieldReports.length})
                    </div>
                    {fieldReports.map((fr) => (
                      <div key={fr.id} className="rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] p-2 space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-[var(--text-primary)]">{fr.reporter_name}</span>
                          <ProvenanceBadge isDemo={fr.is_demo} dataRole={fr.data_role} />
                        </div>
                        <div className="text-[var(--text-secondary)]">{fr.summary}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        {/* Map */}
        <div className="relative min-h-[240px] flex-1 overflow-hidden md:h-full">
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
    </div>
  );
};
