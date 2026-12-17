import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  Compass,
  Layers,
  Plus,
  RefreshCw,
  Route as RouteIcon,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { ResqxMap } from '../components/ResqxMap';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import { TimelineStrip } from '../components/TimelineStrip';

export const CommandCenterPage: React.FC = () => {
  const {
    activeIncident,
    summary,
    availability,
    selectedFeature,
    featureLoading,
    clearFeature,
    refreshIncidents,
    loading,
    error,
  } = useIncident();
  const navigate = useNavigate();

  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [newHazard, setNewHazard] = useState('flood');
  const [newState, setNewState] = useState('Assam');
  const [newDistrict, setNewDistrict] = useState('');
  const [newLat, setNewLat] = useState('26.20');
  const [newLon, setNewLon] = useState('92.12');
  const [submitting, setSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const handleCreateIncident = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setCreateError(null);
    try {
      await apiClient.createIncident({
        name: newName.trim(),
        hazard_type: newHazard,
        mode: 'active',
        state: newState.trim() || undefined,
        district: newDistrict.trim() || undefined,
        lat: Number(newLat),
        lon: Number(newLon),
        source_organization: 'Operator Console Entry',
      });
      setCreateOpen(false);
      setNewName('');
      await refreshIncidents();
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : 'Failed to create incident');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      {/* Compact Operational Status & KPI Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1d3250] bg-[#0b1526] px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          {activeIncident ? (
            <>
              <div className="flex items-center gap-2">
                <span className="font-semibold text-white">{activeIncident.name}</span>
                <ProvenanceBadge
                  isDemo={activeIncident.is_demo}
                  mode={activeIncident.mode}
                  dataRole={activeIncident.data_role}
                />
              </div>
              <div className="hidden xl:flex items-center gap-3 text-[11px] text-slate-300">
                <span>
                  Flood Extent:{' '}
                  <strong className="font-mono text-blue-300">
                    {summary?.flood_area_km2 !== null && summary?.flood_area_km2 !== undefined
                      ? `${summary.flood_area_km2} km²`
                      : 'Not analyzed'}
                  </strong>
                </span>
                <span>
                  Exposed Buildings:{' '}
                  <strong className="font-mono text-amber-300">
                    {summary?.buildings_exposed !== null && summary?.buildings_exposed !== undefined
                      ? `${summary.buildings_exposed} / ${summary.buildings_total}`
                      : 'Not analyzed'}
                  </strong>
                </span>
                <span>
                  Isolated Settlements:{' '}
                  <strong className="font-mono text-red-400">
                    {summary?.settlements_isolated !== null && summary?.settlements_isolated !== undefined
                      ? `${summary.settlements_isolated} / ${summary.settlements_total}`
                      : 'Not analyzed'}
                  </strong>
                </span>
                <span>
                  Exposed Population:{' '}
                  <strong className="font-mono text-slate-400">
                    {summary?.population_exposed !== null && summary?.population_exposed !== undefined
                      ? summary.population_exposed.toLocaleString()
                      : 'Unavailable'}
                  </strong>
                </span>
              </div>
            </>
          ) : (
            <span className="text-slate-400">
              {loading ? 'Loading incidents...' : 'No active incident selected'}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setCreateOpen(true)}
            className="flex items-center gap-1 rounded border border-cyan-500/50 bg-cyan-500/15 px-2.5 py-1 text-[11px] font-medium text-cyan-200 hover:bg-cyan-500/25"
          >
            <Plus className="h-3.5 w-3.5" />
            New Incident
          </button>
          <button
            type="button"
            onClick={() => navigate('/mapping')}
            className="hidden sm:flex items-center gap-1 rounded border border-[#1d3250] bg-[#101e34] px-2 py-1 text-[11px] text-slate-200 hover:border-cyan-500/50"
          >
            <Layers className="h-3.5 w-3.5 text-cyan-400" />
            Analyze Flood
          </button>
          <button
            type="button"
            onClick={() => navigate('/explore')}
            className="hidden sm:flex items-center gap-1 rounded border border-[#1d3250] bg-[#101e34] px-2 py-1 text-[11px] text-slate-200 hover:border-cyan-500/50"
          >
            <Compass className="h-3.5 w-3.5 text-cyan-400" />
            Explore Archive
          </button>
          <button
            type="button"
            onClick={() => void refreshIncidents()}
            title="Refresh incident state"
            className="rounded border border-[#1d3250] bg-[#101e34] p-1 text-slate-300 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Main Map-First Workspace */}
      <div className="relative flex flex-1 overflow-hidden">
        {/* Dominant Interactive Map */}
        <div className="relative flex-1 overflow-hidden">
          <ResqxMap heightClass="h-full" />

          {/* Floating Compact Operational Summary Card (Bottom-Left above scale) */}
          <div className="pointer-events-auto absolute bottom-10 left-3 z-10 w-80 max-w-[calc(100%-1.5rem)] rounded border border-[#1d3250] bg-[#0b1526]/92 p-2.5 text-xs shadow-xl backdrop-blur-sm">
            {error && (
              <EmptyOrUnavailableState
                title="Backend Connection Issue"
                description={error}
                tone="error"
              />
            )}

            {!error && activeIncident && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Operational Summary
                  </span>
                  <button
                    type="button"
                    onClick={() => navigate('/rescue')}
                    className="flex items-center gap-1 text-[10px] text-cyan-300 hover:underline"
                  >
                    <RouteIcon className="h-3 w-3" />
                    Rescue Ops ({summary?.active_missions ?? 0})
                  </button>
                </div>

                <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                  <div className="rounded bg-[#101e34] px-2 py-1">
                    <div className="text-[10px] text-slate-400">Flood Area</div>
                    <div className="font-mono font-semibold text-blue-300">
                      {summary?.flood_area_km2 !== null && summary?.flood_area_km2 !== undefined
                        ? `${summary.flood_area_km2} km²`
                        : 'Not analyzed'}
                    </div>
                  </div>
                  <div className="rounded bg-[#101e34] px-2 py-1">
                    <div className="text-[10px] text-slate-400">Blocked Roads / Bridges</div>
                    <div className="font-mono font-semibold text-red-400">
                      {summary ? `${summary.roads_blocked} / ${summary.bridges_blocked}` : 'Unknown'}
                    </div>
                  </div>
                  <div className="rounded bg-[#101e34] px-2 py-1">
                    <div className="text-[10px] text-slate-400">Hospitals / Shelters</div>
                    <div className="font-mono font-semibold text-emerald-300">
                      {summary ? `${summary.hospitals_total} / ${summary.shelters_total}` : 'Unknown'}
                    </div>
                  </div>
                  <div className="rounded bg-[#101e34] px-2 py-1">
                    <div className="text-[10px] text-slate-400">Pop. Exposure</div>
                    <div className="font-mono font-semibold text-amber-300">
                      {summary?.population_exposed !== null && summary?.population_exposed !== undefined
                        ? summary.population_exposed.toLocaleString()
                        : 'Unavailable'}
                    </div>
                  </div>
                </div>

                {activeIncident.is_demo && (
                  <div className="flex items-start gap-1.5 rounded border border-purple-500/30 bg-purple-950/30 px-2 py-1 text-[10px] text-purple-200">
                    <AlertTriangle className="h-3 w-3 shrink-0 mt-0.5 text-purple-300" />
                    <span>
                      Synthetic DEMO dataset anchored to Assam geography. Click any map feature to inspect backend provenance.
                    </span>
                  </div>
                )}

                {availability && (
                  <div className="flex items-center justify-between border-t border-[#1d3250] pt-1.5 text-[10px] text-slate-400">
                    <span>Imagery: {availability.imagery_status}</span>
                    <span>Infra: {availability.infrastructure_status}</span>
                    <span>Pop: {availability.population_status}</span>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right Contextual Feature Inspection Drawer */}
        {(selectedFeature || featureLoading) && (
          <div className="w-80 shrink-0 h-full z-20">
            <FeatureDetailPanel
              feature={selectedFeature}
              loading={featureLoading}
              onClose={clearFeature}
            />
          </div>
        )}
      </div>

      {/* Bottom Collapsible Imagery & Operations Timeline */}
      <TimelineStrip incidentId={activeIncident?.id} />

      {/* Create Incident Modal */}
      {createOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Create New Incident"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
        >
          <form
            onSubmit={handleCreateIncident}
            className="w-full max-w-md rounded border border-[#1d3250] bg-[#0b1526] p-4 text-xs shadow-2xl space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[#1d3250] pb-2">
              <h2 className="text-sm font-semibold text-white">Create Operational Incident</h2>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                Close
              </button>
            </div>

            {createError && (
              <div className="rounded border border-red-500/40 bg-red-950/30 p-2 text-red-200">
                {createError}
              </div>
            )}

            <div>
              <label className="block text-slate-300 mb-1">Incident Name</label>
              <input
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g., Kaziranga Flood Event"
                className="w-full rounded border border-[#1d3250] bg-[#101e34] px-2.5 py-1.5 text-slate-100"
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-slate-300 mb-1">Hazard Type</label>
                <select
                  value={newHazard}
                  onChange={(e) => setNewHazard(e.target.value)}
                  className="w-full rounded border border-[#1d3250] bg-[#101e34] px-2 py-1.5 text-slate-100"
                >
                  <option value="flood">Flood</option>
                  <option value="cyclone">Cyclone</option>
                  <option value="landslide">Landslide</option>
                  <option value="earthquake">Earthquake</option>
                  <option value="wildfire">Wildfire</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-300 mb-1">State</label>
                <input
                  value={newState}
                  onChange={(e) => setNewState(e.target.value)}
                  className="w-full rounded border border-[#1d3250] bg-[#101e34] px-2.5 py-1.5 text-slate-100"
                />
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block text-slate-300 mb-1">District</label>
                <input
                  value={newDistrict}
                  onChange={(e) => setNewDistrict(e.target.value)}
                  className="w-full rounded border border-[#1d3250] bg-[#101e34] px-2 py-1.5 text-slate-100"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Latitude</label>
                <input
                  type="number"
                  step="any"
                  value={newLat}
                  onChange={(e) => setNewLat(e.target.value)}
                  className="w-full rounded border border-[#1d3250] bg-[#101e34] px-2 py-1.5 text-slate-100"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Longitude</label>
                <input
                  type="number"
                  step="any"
                  value={newLon}
                  onChange={(e) => setNewLon(e.target.value)}
                  className="w-full rounded border border-[#1d3250] bg-[#101e34] px-2 py-1.5 text-slate-100"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="rounded border border-[#1d3250] px-3 py-1.5 text-slate-300 hover:text-white"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded bg-cyan-600 px-3 py-1.5 font-medium text-white hover:bg-cyan-500 disabled:opacity-50"
              >
                {submitting ? 'Creating...' : 'Create Incident'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
