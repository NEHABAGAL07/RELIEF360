import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Package,
  Plus,
  RefreshCw,
  ShieldCheck,
  Users,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import { ModuleHeader } from '../components/ui';

export const ResourceManagementPage: React.FC = () => {
  const { activeIncident } = useIncident();

  const [resources, setResources] = useState<Array<Record<string, any>>>([]);
  const [recommendations, setRecommendations] = useState<Record<string, any> | null>(null);
  const [teams, setTeams] = useState<Array<Record<string, any>>>([]);
  const [priorities, setPriorities] = useState<Array<Record<string, any>>>([]);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  // Clean modal states instead of inline creation forms cluttering lists
  const [addStockOpen, setAddStockOpen] = useState(false);
  const [newResourceType, setNewResourceType] = useState('Rescue Boats');
  const [newResourceQty, setNewResourceQty] = useState('4');
  const [newResourceLoc, setNewResourceLoc] = useState('Forward Staging Base');

  const [addTeamOpen, setAddTeamOpen] = useState(false);
  const [newTeamName, setNewTeamName] = useState('');
  const [newTeamType, setNewTeamType] = useState('NDRF/SDRF');

  const [allocateTargetId, setAllocateTargetId] = useState('');

  const loadAll = useCallback(async () => {
    if (!activeIncident) return;
    setLoading(true);
    try {
      const [ress, recs, tms, pris] = await Promise.all([
        apiClient.listResources(activeIncident.id),
        apiClient.getResourceRecommendations(activeIncident.id),
        apiClient.listTeams(activeIncident.id),
        apiClient.listPriorities(activeIncident.id),
      ]);
      setResources(ress);
      setRecommendations(recs);
      setTeams(tms);
      setPriorities(pris);
      if (pris.length > 0 && !allocateTargetId) {
        setAllocateTargetId(String(pris[0].settlement_id || ''));
      }
    } catch {
      // Handled gracefully
    } finally {
      setLoading(false);
    }
  }, [activeIncident, allocateTargetId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const totalAvailable = resources.reduce((acc, r) => acc + Number(r.available_quantity || 0), 0);
  const totalRemaining = resources.reduce((acc, r) => acc + Number(r.remaining_quantity || 0), 0);
  const totalAllocated = resources.reduce((acc, r) => acc + Number(r.allocated_quantity || 0), 0);
  const shortageItems = resources.filter((r) => Number(r.remaining_quantity || 0) <= 0);
  const deployableTeams = teams.filter(
    (t) => t.status === 'available' || t.status === 'en_route'
  ).length;

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-[var(--bg-canvas)]">
      <ModuleHeader
        title="Resources & Rescue Teams"
        description="Track equipment availability, detect shortages, allocate stock to settlements, and manage rescue units"
        icon={<Package className="h-4 w-4" />}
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
            <button
              type="button"
              onClick={() => void loadAll()}
              disabled={!activeIncident || loading}
              className="flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
            <button
              type="button"
              disabled={!activeIncident}
              onClick={() => setAddTeamOpen(true)}
              className="flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
            >
              <Users className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Register Team
            </button>
            <button
              type="button"
              disabled={!activeIncident}
              onClick={() => setAddStockOpen(true)}
              className="r360-btn-primary flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[11px] font-medium disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Register Stock
            </button>
          </>
        }
      />

      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-6xl space-y-6 text-xs">
          {notice && (
            <div className="r360-badge-info rounded-lg px-3.5 py-2.5 text-[11px]">{notice}</div>
          )}

          {!activeIncident ? (
            <EmptyOrUnavailableState
              title="No Incident Selected"
              description="Select an incident from the top bar to manage staging supplies, rescue teams, and allocations."
            />
          ) : (
            <>
              {/* Readiness Summary (3 focused metrics) */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="r360-panel rounded-xl p-4 space-y-1.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Available Stock Remaining
                  </div>
                  <div className="flex items-baseline justify-between">
                    <span className="font-mono-data text-3xl font-semibold text-[var(--text-primary)]">
                      {totalRemaining}
                    </span>
                    <span className="font-mono-data text-[11px] text-[var(--text-muted)]">
                      {totalAllocated} allocated / {totalAvailable} total
                    </span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-[var(--bg-muted)]">
                    <div
                      className="h-full rounded-full bg-[var(--accent-primary)] transition-all duration-300"
                      style={{
                        width: `${totalAvailable > 0 ? Math.round((totalRemaining / totalAvailable) * 100) : 0}%`,
                      }}
                    />
                  </div>
                </div>

                <div className="r360-panel rounded-xl p-4 space-y-1.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Rescue Unit Readiness
                  </div>
                  <div className="flex items-baseline justify-between">
                    <span className="font-mono-data text-3xl font-semibold text-[var(--text-primary)]">
                      {deployableTeams}
                    </span>
                    <span className="font-mono-data text-[11px] text-[var(--text-muted)]">
                      of {teams.length} registered units
                    </span>
                  </div>
                  <p className="text-[11px] text-[var(--text-muted)]">
                    Units currently available or en route
                  </p>
                </div>

                <div className="r360-forest rounded-xl p-4 space-y-1.5 shadow-sm">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#F5F5F2]/80 dark:text-[#B8B8FF]">
                    Supply Shortages
                  </div>
                  <div className="flex items-baseline justify-between">
                    <span
                      className={`font-mono-data text-3xl font-semibold ${
                        shortageItems.length > 0
                          ? 'text-[#FFFFFF] dark:text-[#C9E8FF] underline decoration-[#8F252D] dark:decoration-[#FF7A85] decoration-2 underline-offset-4'
                          : 'text-[#FFFFFF] dark:text-[#C9E8FF]'
                      }`}
                    >
                      {shortageItems.length}
                    </span>
                    <span className="text-[11px] text-[#F5F5F2]/80 dark:text-[#B8B8FF]">depleted pools</span>
                  </div>
                  <p className="text-[11px] text-[#F5F5F2]/90 dark:text-[#B0CFEA]">
                    {shortageItems.length > 0
                      ? `Depleted: ${shortageItems.map((s) => s.resource_type).join(', ')}`
                      : 'No fully depleted stock lines'}
                  </p>
                </div>
              </div>

              {/* Advisory Notice */}
              <div className="r360-badge-warning flex items-center gap-2 rounded-lg px-3.5 py-2 text-[11px]">
                <ShieldCheck className="h-4 w-4 shrink-0" />
                <span>
                  {recommendations?.advisory_label ||
                    'DECISION SUPPORT ONLY — Resource counts & allocations require human review.'}
                </span>
              </div>

              {/* 2-Column Management Workspace */}
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                {/* Left: Resource Inventory & Allocation */}
                <section className="space-y-3 lg:col-span-7">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                        Staging Inventory &amp; Dispatch ({resources.length})
                      </h2>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        Allocate supplies directly to priority settlements
                      </p>
                    </div>
                    {priorities.length > 0 && (
                      <select
                        aria-label="Target settlement for allocation"
                        value={allocateTargetId}
                        onChange={(e) => setAllocateTargetId(e.target.value)}
                        className="r360-input rounded-lg px-2.5 py-1.5 text-[11px]"
                      >
                        {priorities.map((p) => (
                          <option key={p.settlement_id} value={p.settlement_id}>
                            Target: #{p.rank} {p.settlement_name}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>

                  {resources.length === 0 ? (
                    <EmptyOrUnavailableState
                      title="No Resource Stock Registered"
                      description="Register boats, ambulances, medical supplies, or food & water using Register Stock."
                    />
                  ) : (
                    <div className="space-y-2.5">
                      {resources.map((res) => {
                        const avail = Math.max(1, Number(res.available_quantity || 0));
                        const rem = Number(res.remaining_quantity || 0);
                        const pct = Math.max(0, Math.min(100, Math.round((rem / avail) * 100)));
                        const depleted = rem <= 0;

                        return (
                          <div
                            key={res.id}
                            className="r360-panel flex flex-col gap-2.5 rounded-xl p-4 sm:flex-row sm:items-center sm:justify-between"
                          >
                            <div className="min-w-0 flex-1 space-y-1.5">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-semibold text-[var(--text-primary)]">
                                  {res.resource_type}
                                </span>
                                {depleted && (
                                  <span className="r360-badge-critical inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase">
                                    <AlertTriangle className="h-2.5 w-2.5" />
                                    Shortage
                                  </span>
                                )}
                              </div>
                              <div className="text-[11px] text-[var(--text-muted)]">
                                Depot: {res.location_name}
                              </div>
                              <div className="flex items-center gap-3">
                                <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--bg-muted)]">
                                  <div
                                    className={`h-full rounded-full transition-all duration-300 ${
                                      depleted ? 'bg-[var(--accent-action)]' : 'bg-[var(--accent-primary)]'
                                    }`}
                                    style={{ width: `${pct}%` }}
                                  />
                                </div>
                                <span className="shrink-0 font-mono-data text-[11px] text-[var(--text-secondary)]">
                                  {rem} / {avail} {res.unit}
                                </span>
                              </div>
                            </div>

                            {rem > 0 && (
                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    await apiClient.allocateResource(activeIncident.id, {
                                      resource_id: res.id,
                                      quantity: 1,
                                      target_settlement_id:
                                        allocateTargetId || priorities[0]?.settlement_id || undefined,
                                      notes: 'Resource Management Console dispatch',
                                    });
                                    setNotice(
                                      `Allocated 1 ${res.unit} of ${res.resource_type}.`
                                    );
                                    await loadAll();
                                  } catch (err) {
                                    setNotice(
                                      err instanceof Error ? err.message : 'Allocation failed.'
                                    );
                                  }
                                }}
                                className="r360-btn-primary shrink-0 rounded-lg px-3 py-1.5 text-[11px] font-medium"
                              >
                                Allocate 1
                              </button>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>

                {/* Right: Rescue Teams & Explainable Recommendations */}
                <section className="space-y-5 lg:col-span-5">
                  <div className="space-y-2.5">
                    <div>
                      <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                        Rescue Teams ({teams.length})
                      </h2>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        Update live deployment status per unit
                      </p>
                    </div>
                    {teams.length === 0 ? (
                      <EmptyOrUnavailableState
                        title="No Teams Registered"
                        description="Use Register Team to add NDRF, SDRF, medical, or boat squads."
                      />
                    ) : (
                      <div className="r360-panel divide-y divide-[var(--border-subtle)] overflow-hidden rounded-xl">
                        {teams.map((tm) => (
                          <div
                            key={tm.id}
                            className="flex items-center justify-between gap-2 px-4 py-3"
                          >
                            <div className="min-w-0">
                              <div className="truncate font-medium text-[var(--text-primary)]">
                                {tm.name}
                              </div>
                              <div className="text-[10px] text-[var(--text-muted)]">
                                {tm.team_type}
                              </div>
                            </div>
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
                                  setNotice(
                                    err instanceof Error ? err.message : 'Status update failed.'
                                  );
                                }
                              }}
                              className="r360-input rounded-md px-2 py-1 text-[11px]"
                            >
                              <option value="available">available</option>
                              <option value="en_route">en_route</option>
                              <option value="deployed">deployed</option>
                              <option value="returning">returning</option>
                              <option value="offline">offline</option>
                            </select>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {(recommendations?.recommendations?.length ?? 0) > 0 && (
                    <div className="r360-panel rounded-xl p-4 space-y-2.5">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                        Explainable Allocation Priorities
                      </div>
                      <div className="divide-y divide-[var(--border-subtle)]">
                        {recommendations!.recommendations.map((rec: Record<string, any>) => (
                          <div key={rec.settlement_id} className="py-2 first:pt-0 last:pb-0">
                            <div className="font-medium text-[var(--text-primary)]">
                              #{rec.priority_rank} {rec.settlement_name}
                            </div>
                            <div className="mt-0.5 text-[11px] text-[var(--status-info-text)]">
                              {(rec.suggested_resources || []).join(' · ')}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </section>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Register Stock Modal */}
      {addStockOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Register Resource Stock"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
        >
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
                setAddStockOpen(false);
                setNotice(`Resource stock registered: ${newResourceType.trim()}.`);
                await loadAll();
              } catch (err) {
                setNotice(err instanceof Error ? err.message : 'Failed to register resource.');
              }
            }}
            className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">Register Resource Stock</h2>
              <button type="button" onClick={() => setAddStockOpen(false)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-[var(--text-secondary)]">Equipment / Supply</label>
                <input
                  required
                  value={newResourceType}
                  onChange={(e) => setNewResourceType(e.target.value)}
                  className="r360-input w-full rounded-md px-2.5 py-1.5"
                />
              </div>
              <div>
                <label className="mb-1 block text-[var(--text-secondary)]">Quantity</label>
                <input
                  required
                  type="number"
                  min={1}
                  value={newResourceQty}
                  onChange={(e) => setNewResourceQty(e.target.value)}
                  className="r360-input w-full rounded-md px-2.5 py-1.5 font-mono-data"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-[var(--text-secondary)]">Depot / Staging Base</label>
              <input
                value={newResourceLoc}
                onChange={(e) => setNewResourceLoc(e.target.value)}
                className="r360-input w-full rounded-md px-2.5 py-1.5"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setAddStockOpen(false)}
                className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)]"
              >
                Cancel
              </button>
              <button type="submit" className="r360-btn-primary rounded-md px-3.5 py-1.5 font-medium">
                Save Stock
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Register Team Modal */}
      {addTeamOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Register Rescue Team"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
        >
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
                setAddTeamOpen(false);
                setNotice('Rescue team registered.');
                await loadAll();
              } catch (err) {
                setNotice(err instanceof Error ? err.message : 'Team creation failed.');
              }
            }}
            className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">Register Rescue Team</h2>
              <button type="button" onClick={() => setAddTeamOpen(false)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-[var(--text-secondary)]">Unit Name / Callsign</label>
              <input
                required
                value={newTeamName}
                onChange={(e) => setNewTeamName(e.target.value)}
                placeholder="e.g., NDRF Boat Unit 4"
                className="r360-input w-full rounded-md px-2.5 py-1.5"
              />
            </div>
            <div>
              <label className="mb-1 block text-[var(--text-secondary)]">Specialization</label>
              <select
                value={newTeamType}
                onChange={(e) => setNewTeamType(e.target.value)}
                className="r360-input w-full rounded-md px-2.5 py-1.5"
              >
                <option value="NDRF/SDRF">NDRF/SDRF</option>
                <option value="Medical">Medical</option>
                <option value="Boat Rescue">Boat Rescue</option>
                <option value="Engineering">Engineering</option>
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setAddTeamOpen(false)}
                className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)]"
              >
                Cancel
              </button>
              <button type="submit" className="r360-btn-primary rounded-md px-3.5 py-1.5 font-medium">
                Save Team
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
