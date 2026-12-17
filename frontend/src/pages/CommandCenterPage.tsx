import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Compass,
  Layers,
  Plus,
  RefreshCw,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
<<<<<<< HEAD
import { Relief360Map } from '../components/Relief360Map';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
=======
import { ResqxMap } from '../components/ResqxMap';
import { ProvenanceBadge } from '../components/StatusBadges';
>>>>>>> 050708e (command center)
import { TimelineStrip } from '../components/TimelineStrip';
import { CriticalIntelligencePanel } from '../components/command-center/CriticalIntelligencePanel';
import { EmergencyOperationsPanel } from '../components/command-center/EmergencyOperationsPanel';
import { IncidentDetailDrawer } from '../components/command-center/IncidentDetailDrawer';
import { LiveActivityFeed } from '../components/command-center/LiveActivityFeed';
import { NationalKpiStrip } from '../components/command-center/NationalKpiStrip';
import { SituationReportPanel } from '../components/command-center/SituationReportPanel';
import type {
  ActivityEvent,
  CommandCenterMapLayersResponse,
  CriticalIntelligenceResponse,
  IntelligenceItem,
  KpiCard,
  NationalIncidentMarkerDetail,
  NationalOverviewResponse,
  OperationsStatusResponse,
  SituationReportResponse,
} from '../types/resqx';

export const CommandCenterPage: React.FC = () => {
  const {
    activeIncident,
    summary,
    selectedFeature,
    featureLoading,
    clearFeature,
    selectIncident,
    refreshIncidents,
    loading: contextLoading,
    error: contextError,
  } = useIncident();
  const navigate = useNavigate();

  // Scope & operational dashboard state
  const [scopeMode, setScopeMode] = useState<'national' | 'incident'>('national');
  const [includeDemo, setIncludeDemo] = useState(true);

  const [overview, setOverview] = useState<NationalOverviewResponse | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [overviewError, setOverviewError] = useState<string | null>(null);

  const [mapLayers, setMapLayers] = useState<CommandCenterMapLayersResponse | null>(null);
  const [mapLoading, setMapLoading] = useState(false);

  const [intelligence, setIntelligence] = useState<CriticalIntelligenceResponse | null>(null);
  const [intelLoading, setIntelLoading] = useState(true);
  const [intelError, setIntelError] = useState<string | null>(null);

  const [operations, setOperations] = useState<OperationsStatusResponse | null>(null);
  const [opsLoading, setOpsLoading] = useState(true);
  const [opsError, setOpsError] = useState<string | null>(null);

  const [situationReport, setSituationReport] = useState<SituationReportResponse | null>(null);
  const [reportLoading, setReportLoading] = useState(true);
  const [reportGenerating, setReportGenerating] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);

  const [selectedMarkerIncident, setSelectedMarkerIncident] =
    useState<NationalIncidentMarkerDetail | null>(null);
  const [flyTarget, setFlyTarget] = useState<{
    center?: [number, number];
    zoom?: number;
    bbox?: [number, number, number, number];
    key?: string | number;
  } | null>(null);

  // Create incident modal state
  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [newHazard, setNewHazard] = useState('flood');
  const [newState, setNewState] = useState('Assam');
  const [newDistrict, setNewDistrict] = useState('');
  const [newLat, setNewLat] = useState('26.20');
  const [newLon, setNewLon] = useState('92.12');
  const [submitting, setSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const scopedIncidentId = scopeMode === 'incident' ? activeIncident?.id : undefined;

  const loadOverview = useCallback(async () => {
    setOverviewLoading(true);
    try {
      const data = await apiClient.getCommandCenterOverview({
        include_demo: includeDemo,
        incident_id: scopedIncidentId,
      });
      setOverview(data);
      setOverviewError(null);
    } catch (err) {
      setOverviewError(err instanceof Error ? err.message : 'Failed to load national overview');
    } finally {
      setOverviewLoading(false);
    }
  }, [includeDemo, scopedIncidentId]);

  const loadMapLayers = useCallback(async () => {
    setMapLoading(true);
    try {
      const data = await apiClient.getCommandCenterMapLayers({
        include_demo: includeDemo,
      });
      setMapLayers(data);
    } catch {
      // Map retains last valid layers or fallback basemap
    } finally {
      setMapLoading(false);
    }
  }, [includeDemo]);

  const loadIntelligence = useCallback(async () => {
    setIntelLoading(true);
    try {
      const data = await apiClient.getCriticalIntelligence({
        include_demo: includeDemo,
        incident_id: scopedIncidentId,
      });
      setIntelligence(data);
      setIntelError(null);
    } catch (err) {
      setIntelError(err instanceof Error ? err.message : 'Failed to compute critical intelligence');
    } finally {
      setIntelLoading(false);
    }
  }, [includeDemo, scopedIncidentId]);

  const loadOperations = useCallback(async () => {
    setOpsLoading(true);
    try {
      const data = await apiClient.getOperationsStatus({
        include_demo: includeDemo,
        incident_id: scopedIncidentId,
      });
      setOperations(data);
      setOpsError(null);
    } catch (err) {
      setOpsError(err instanceof Error ? err.message : 'Failed to fetch operations readiness');
    } finally {
      setOpsLoading(false);
    }
  }, [includeDemo, scopedIncidentId]);

  const loadSituationReport = useCallback(async () => {
    setReportLoading(true);
    try {
      const data = await apiClient.getSituationReport({
        include_demo: includeDemo,
        incident_id: scopedIncidentId,
      });
      setSituationReport(data);
      setReportError(null);
    } catch (err) {
      setReportError(err instanceof Error ? err.message : 'Failed to load situation report');
    } finally {
      setReportLoading(false);
    }
  }, [includeDemo, scopedIncidentId]);

  const refreshAllCommandCenter = useCallback(async () => {
    await Promise.all([
      loadOverview(),
      loadMapLayers(),
      loadIntelligence(),
      loadOperations(),
      loadSituationReport(),
    ]);
  }, [loadOverview, loadMapLayers, loadIntelligence, loadOperations, loadSituationReport]);

  useEffect(() => {
    void refreshAllCommandCenter();
  }, [refreshAllCommandCenter]);

  const handleGenerateSitRep = async () => {
    setReportGenerating(true);
    setReportError(null);
    try {
      const created = await apiClient.generateSituationReport({
        include_demo: includeDemo,
        incident_id: scopedIncidentId,
      });
      setSituationReport(created);
    } catch (err) {
      setReportError(err instanceof Error ? err.message : 'Failed to generate situation report');
    } finally {
      setReportGenerating(false);
    }
  };

  const handleMarkReportReviewed = async (reportId: string, reviewer: string) => {
    try {
      const updated = await apiClient.reviewSituationReport(reportId, reviewer || 'Nodal Officer');
      setSituationReport(updated);
    } catch (err) {
      setReportError(err instanceof Error ? err.message : 'Failed to approve situation report');
    }
  };

  const handleFocusIntelligenceItem = (item: IntelligenceItem) => {
    if (item.incident_id) {
      selectIncident(item.incident_id);
    }
    if (item.bbox && item.bbox.length === 4) {
      setFlyTarget({ bbox: item.bbox, key: `${item.id}_${Date.now()}` });
    } else if (item.coordinates && item.coordinates.length === 2) {
      setFlyTarget({ center: item.coordinates, zoom: 11, key: `${item.id}_${Date.now()}` });
    }
  };

  const handleSelectActivityEvent = (ev: ActivityEvent) => {
    if (ev.incident_id) {
      selectIncident(ev.incident_id);
    }
    if (ev.coordinates && ev.coordinates.length === 2) {
      setFlyTarget({ center: ev.coordinates, zoom: 11, key: `${ev.id}_${Date.now()}` });
    }
  };

  const handleKpiClick = (card: KpiCard) => {
    if (card.detail_route) {
      navigate(card.detail_route);
    }
  };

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
      await Promise.all([refreshIncidents(), refreshAllCommandCenter()]);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : 'Failed to create incident');
    } finally {
      setSubmitting(false);
    }
  };

  const showFeatureDrawer = Boolean(selectedFeature || featureLoading);
  const showIncidentDrawer = !showFeatureDrawer && Boolean(selectedMarkerIncident);

  return (
<<<<<<< HEAD
    <div className="flex h-full w-full flex-col overflow-hidden">
      {/* Compact Operational Status & KPI Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1c2c5c] bg-[#081126] px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-3">
=======
    <div className="flex h-full w-full flex-col overflow-hidden bg-[#060d18]">
      {/* Compact Command Header Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1d3250] bg-[#0b1526] px-3 py-2 text-xs shrink-0">
        <div className="flex flex-wrap items-center gap-3 min-w-0">
>>>>>>> 050708e (command center)
          {activeIncident ? (
            <>
              <div className="flex items-center gap-2 min-w-0">
                <span className="truncate font-semibold text-white">{activeIncident.name}</span>
                <ProvenanceBadge
                  isDemo={activeIncident.is_demo}
                  mode={activeIncident.mode}
                  dataRole={activeIncident.data_role}
                />
              </div>
<<<<<<< HEAD
              <div className="kpis">
=======
              <div className="hidden 2xl:flex items-center gap-3 text-[11px] text-slate-300">
>>>>>>> 050708e (command center)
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
                  <strong className="font-mono text-slate-300">
                    {summary?.population_exposed !== null && summary?.population_exposed !== undefined
                      ? summary.population_exposed.toLocaleString()
                      : 'Unavailable'}
                  </strong>
                </span>
              </div>
            </>
          ) : (
            <span className="text-slate-400">
              {contextLoading
                ? 'Loading incidents...'
                : contextError || 'National Command Overview Active'}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {/* Scope Selector */}
          <div className="flex rounded border border-[#1d3250] bg-[#101e34] p-0.5 text-[10px]">
            <button
              type="button"
              onClick={() => setScopeMode('national')}
              className={`rounded px-2 py-0.5 font-medium ${
                scopeMode === 'national'
                  ? 'bg-cyan-500/20 text-cyan-200'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              National
            </button>
            <button
              type="button"
              disabled={!activeIncident}
              onClick={() => setScopeMode('incident')}
              className={`rounded px-2 py-0.5 font-medium disabled:opacity-40 ${
                scopeMode === 'incident'
                  ? 'bg-cyan-500/20 text-cyan-200'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Selected Incident
            </button>
          </div>

          <label className="hidden md:flex items-center gap-1.5 rounded border border-[#1d3250] bg-[#101e34] px-2 py-1 text-[11px] text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={includeDemo}
              onChange={(e) => setIncludeDemo(e.target.checked)}
              className="accent-cyan-400"
            />
            Include Demo
          </label>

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
            className="hidden sm:flex items-center gap-1 rounded border border-[#1c2c5c] bg-[#0e1a38] px-2 py-1 text-[11px] text-slate-200 hover:border-cyan-500/50"
          >
            <Layers className="h-3.5 w-3.5 text-cyan-400" />
            Analyze Flood
          </button>
          <button
            type="button"
            onClick={() => navigate('/explore')}
            className="hidden sm:flex items-center gap-1 rounded border border-[#1c2c5c] bg-[#0e1a38] px-2 py-1 text-[11px] text-slate-200 hover:border-cyan-500/50"
          >
            <Compass className="h-3.5 w-3.5 text-cyan-400" />
            Explore Archive
          </button>
          <button
            type="button"
<<<<<<< HEAD
            onClick={() => void refreshIncidents()}
            title="Refresh incident state"
            className="rounded border border-[#1c2c5c] bg-[#0e1a38] p-1 text-slate-300 hover:text-white"
=======
            onClick={() => {
              void refreshIncidents();
              void refreshAllCommandCenter();
            }}
            title="Refresh Command Center"
            aria-label="Refresh Command Center"
            className="rounded border border-[#1d3250] bg-[#101e34] p-1 text-slate-300 hover:text-white"
>>>>>>> 050708e (command center)
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

<<<<<<< HEAD
      {/* Main Map-First Workspace */}
      <div className="relative flex flex-1 overflow-hidden">
        {/* Dominant Interactive Map */}
        <div className="relative flex-1 overflow-hidden">
          <Relief360Map heightClass="h-full" />

          {/* Floating Compact Operational Summary Card (Bottom-Left above scale) */}
          <div className="pointer-events-auto absolute bottom-10 left-3 z-10 w-80 max-w-[calc(100%-1.5rem)] rounded border border-[#1c2c5c] bg-[#081126]/92 p-2.5 text-xs shadow-xl backdrop-blur-sm">
            {error && (
              <EmptyOrUnavailableState
                title="Backend Connection Issue"
                description={error}
                tone="error"
=======
      {/* Main Operational Scrollable Canvas */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {/* 1. National Situation Overview (6 Dynamic KPI Cards) */}
        <NationalKpiStrip
          overview={overview}
          loading={overviewLoading}
          error={overviewError}
          onCardClick={handleKpiClick}
          onRetry={() => void loadOverview()}
        />

        {/* Compact Active Incident Summary Bar for smaller screens where 2xl bar is hidden */}
        {activeIncident && (
          <div className="flex 2xl:hidden flex-wrap items-center gap-x-4 gap-y-1 rounded border border-[#1d3250] bg-[#0b1526]/80 px-3 py-1.5 text-[11px] text-slate-300">
            <span>
              Active Focus: <strong className="text-white">{activeIncident.name}</strong>
            </span>
            <span>
              Flood Extent:{' '}
              <strong className="font-mono text-blue-300">
                {summary?.flood_area_km2 !== null && summary?.flood_area_km2 !== undefined
                  ? `${summary.flood_area_km2} km²`
                  : 'Not analyzed'}
              </strong>
            </span>
            <span>
              Exposed Pop.:{' '}
              <strong className="font-mono text-slate-200">
                {summary?.population_exposed !== null && summary?.population_exposed !== undefined
                  ? summary.population_exposed.toLocaleString()
                  : 'Unavailable'}
              </strong>
            </span>
          </div>
        )}

        {/* 2. National Live Disaster Map + Critical Intelligence Panel */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
          <div className="relative lg:col-span-8 flex h-[440px] sm:h-[500px] xl:h-[560px] rounded border border-[#1d3250] bg-[#0b1526] overflow-hidden">
            <div className="relative flex-1 overflow-hidden">
              <ResqxMap
                heightClass="h-full"
                commandCenterMode
                nationalMapData={mapLayers}
                mapLoading={mapLoading}
                onRefreshMap={() => void loadMapLayers()}
                flyToTarget={flyTarget}
                onSelectNationalIncident={(incId) => selectIncident(incId)}
                onSelectIncidentDetail={(detail) => {
                  clearFeature();
                  setSelectedMarkerIncident(detail);
                }}
>>>>>>> 050708e (command center)
              />
            </div>

            {showFeatureDrawer && (
              <div className="absolute inset-y-0 right-0 w-full sm:static sm:w-80 shrink-0 h-full z-30">
                <FeatureDetailPanel
                  feature={selectedFeature}
                  loading={featureLoading}
                  onClose={clearFeature}
                />
              </div>
            )}

<<<<<<< HEAD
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
                  <div className="rounded bg-[#0e1a38] px-2 py-1">
                    <div className="text-[10px] text-slate-400">Flood Area</div>
                    <div className="font-mono font-semibold text-blue-300">
                      {summary?.flood_area_km2 !== null && summary?.flood_area_km2 !== undefined
                        ? `${summary.flood_area_km2} km²`
                        : 'Not analyzed'}
                    </div>
                  </div>
                  <div className="rounded bg-[#0e1a38] px-2 py-1">
                    <div className="text-[10px] text-slate-400">Blocked Roads / Bridges</div>
                    <div className="font-mono font-semibold text-red-400">
                      {summary ? `${summary.roads_blocked} / ${summary.bridges_blocked}` : 'Unknown'}
                    </div>
                  </div>
                  <div className="rounded bg-[#0e1a38] px-2 py-1">
                    <div className="text-[10px] text-slate-400">Hospitals / Shelters</div>
                    <div className="font-mono font-semibold text-emerald-300">
                      {summary ? `${summary.hospitals_total} / ${summary.shelters_total}` : 'Unknown'}
                    </div>
                  </div>
                  <div className="rounded bg-[#0e1a38] px-2 py-1">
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
                  <div className="flex items-center justify-between border-t border-[#1c2c5c] pt-1.5 text-[10px] text-slate-400">
                    <span>Imagery: {availability.imagery_status}</span>
                    <span>Infra: {availability.infrastructure_status}</span>
                    <span>Pop: {availability.population_status}</span>
                  </div>
                )}
=======
            {showIncidentDrawer && (
              <div className="absolute inset-y-0 right-0 w-full sm:static sm:w-80 shrink-0 h-full z-30">
                <IncidentDetailDrawer
                  incident={selectedMarkerIncident}
                  onClose={() => setSelectedMarkerIncident(null)}
                />
>>>>>>> 050708e (command center)
              </div>
            )}
          </div>

          <div className="lg:col-span-4 h-[440px] sm:h-[500px] xl:h-[560px]">
            <CriticalIntelligencePanel
              intelligence={intelligence}
              loading={intelLoading}
              error={intelError}
              onFocusItem={handleFocusIntelligenceItem}
              onRefresh={() => void loadIntelligence()}
            />
          </div>
        </div>

        {/* 3. Live Activity Feed + Emergency Operations Status */}
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-3">
          <div className="xl:col-span-5">
            <LiveActivityFeed
              includeDemo={includeDemo}
              incidentId={scopedIncidentId}
              onSelectEvent={handleSelectActivityEvent}
              onLiveEvents={() => {
                void refreshIncidents();
                void refreshAllCommandCenter();
              }}
            />
          </div>
          <div className="xl:col-span-7">
            <EmergencyOperationsPanel
              operations={operations}
              loading={opsLoading}
              error={opsError}
              onRefresh={() => void loadOperations()}
              onFocusCoords={(coords) =>
                setFlyTarget({ center: coords, zoom: 12, key: `team_${Date.now()}` })
              }
            />
          </div>
        </div>

        {/* 4. AI Situation Report */}
        <SituationReportPanel
          report={situationReport}
          loading={reportLoading}
          generating={reportGenerating}
          error={reportError}
          onGenerate={() => void handleGenerateSitRep()}
          onMarkReviewed={(id, reviewer) => void handleMarkReportReviewed(id, reviewer)}
        />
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
            className="w-full max-w-md rounded border border-[#1c2c5c] bg-[#081126] p-4 text-xs shadow-2xl space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[#1c2c5c] pb-2">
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
                className="w-full rounded border border-[#1c2c5c] bg-[#0e1a38] px-2.5 py-1.5 text-slate-100"
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-slate-300 mb-1">Hazard Type</label>
                <select
                  value={newHazard}
                  onChange={(e) => setNewHazard(e.target.value)}
                  className="w-full rounded border border-[#1c2c5c] bg-[#0e1a38] px-2 py-1.5 text-slate-100"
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
                  className="w-full rounded border border-[#1c2c5c] bg-[#0e1a38] px-2.5 py-1.5 text-slate-100"
                />
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block text-slate-300 mb-1">District</label>
                <input
                  value={newDistrict}
                  onChange={(e) => setNewDistrict(e.target.value)}
                  className="w-full rounded border border-[#1c2c5c] bg-[#0e1a38] px-2 py-1.5 text-slate-100"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Latitude</label>
                <input
                  type="number"
                  step="any"
                  value={newLat}
                  onChange={(e) => setNewLat(e.target.value)}
                  className="w-full rounded border border-[#1c2c5c] bg-[#0e1a38] px-2 py-1.5 text-slate-100"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Longitude</label>
                <input
                  type="number"
                  step="any"
                  value={newLon}
                  onChange={(e) => setNewLon(e.target.value)}
                  className="w-full rounded border border-[#1c2c5c] bg-[#0e1a38] px-2 py-1.5 text-slate-100"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="rounded border border-[#1c2c5c] px-3 py-1.5 text-slate-300 hover:text-white"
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
