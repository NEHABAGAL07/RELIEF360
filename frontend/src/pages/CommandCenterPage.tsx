import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  ChevronDown,
  Clock,
  FileText,
  Layers,
  Plus,
  RefreshCw,
  Shield,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { ProvenanceBadge } from '../components/StatusBadges';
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
} from '../types/relief360';

export const CommandCenterPage: React.FC = () => {
  const {
    incidents,
    activeIncident,
    summary,
    selectedFeature,
    featureLoading,
    clearFeature,
    selectIncident,
    refreshIncidents,
    loading: contextLoading,
    error: contextError,
    includeDemo: ctxIncludeDemo,
    setIncludeDemo: ctxSetIncludeDemo,
  } = useIncident();
  const navigate = useNavigate();

  const [scopeMode, setScopeMode] = useState<'national' | 'incident'>('national');
  const [localIncludeDemo, setLocalIncludeDemo] = useState(true);
  const includeDemo =
    typeof ctxSetIncludeDemo === 'function' ? (ctxIncludeDemo ?? true) : localIncludeDemo;
  const setIncludeDemo = (val: boolean) => {
    setLocalIncludeDemo(val);
    if (typeof ctxSetIncludeDemo === 'function') {
      ctxSetIncludeDemo(val);
    }
  };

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

  // Slide-over drawer for secondary details (Operations snapshot, Live Activity, Situation Report, Timeline)
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState<'activity' | 'operations' | 'sitrep' | 'timeline'>('activity');
  const [optionsOpen, setOptionsOpen] = useState(false);

  // Create incident modal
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
      // Keep last valid map state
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
    <div className="relative flex h-full w-full flex-col overflow-hidden bg-[var(--bg-canvas)]">
      {/* Main Spacious Monitor Canvas */}
      <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-[1440px] space-y-6">
          {/* Clean Executive Header */}
          <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-lg font-semibold tracking-tight text-[var(--text-primary)] sm:text-xl">
                  {activeIncident ? activeIncident.name : contextLoading ? 'Loading Monitor...' : 'Operational Monitor'}
                </h1>
                {activeIncident && (
                  <ProvenanceBadge
                    isDemo={activeIncident.is_demo}
                    mode={activeIncident.mode}
                    dataRole={activeIncident.data_role}
                  />
                )}
              </div>
              <p className="text-xs text-[var(--text-muted)]">
                {activeIncident ? (
                  <>
                    Flood extent{' '}
                    <span className="font-mono-data font-medium text-[var(--text-secondary)]">
                      {summary?.flood_area_km2 !== null && summary?.flood_area_km2 !== undefined
                        ? `${summary.flood_area_km2} km²`
                        : 'Not analyzed'}
                    </span>
                    {' · '}Isolated settlements{' '}
                    <span className="font-mono-data font-medium text-[var(--text-secondary)]">
                      {summary?.settlements_isolated !== null && summary?.settlements_isolated !== undefined
                        ? `${summary.settlements_isolated} of ${summary.settlements_total}`
                        : 'Not analyzed'}
                    </span>
                    {' · '}Exposed population{' '}
                    <span className="font-mono-data font-medium text-[var(--text-secondary)]">
                      {summary?.population_exposed !== null && summary?.population_exposed !== undefined
                        ? summary.population_exposed.toLocaleString()
                        : 'Unavailable'}
                    </span>
                  </>
                ) : (
                  contextError || 'National disaster monitoring, active incidents, and immediate escalations.'
                )}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <div className="flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setScopeMode('national')}
                  className={`rounded-md px-3 py-1 font-medium transition-colors ${
                    scopeMode === 'national'
                      ? 'bg-[var(--bg-panel)] text-[var(--text-primary)] shadow-sm'
                      : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  National
                </button>
                <button
                  type="button"
                  disabled={!activeIncident}
                  onClick={() => setScopeMode('incident')}
                  className={`rounded-md px-3 py-1 font-medium transition-colors disabled:opacity-40 ${
                    scopeMode === 'incident'
                      ? 'bg-[var(--bg-panel)] text-[var(--text-primary)] shadow-sm'
                      : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  Selected Incident
                </button>
              </div>

              <button
                type="button"
                onClick={() => {
                  setDrawerTab('activity');
                  setDrawerOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--text-primary)]"
              >
                <Activity className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                <span>Activity &amp; SitRep</span>
              </button>

              <div className="relative">
                <button
                  type="button"
                  aria-expanded={optionsOpen}
                  onClick={() => setOptionsOpen((v) => !v)}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[var(--border-strong)]"
                >
                  <span>Options</span>
                  <ChevronDown className="h-3 w-3" />
                </button>
                {optionsOpen && (
                  <div className="r360-panel absolute right-0 top-full z-40 mt-1.5 w-52 rounded-xl p-2 shadow-xl space-y-1 text-[11px]">
                    <label className="flex items-center justify-between rounded-md px-2.5 py-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] cursor-pointer">
                      <span>Include Demo Data</span>
                      <input
                        type="checkbox"
                        checked={includeDemo}
                        onChange={(e) => setIncludeDemo(e.target.checked)}
                        className="accent-[var(--accent-primary)]"
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setOptionsOpen(false);
                        void refreshIncidents();
                        void refreshAllCommandCenter();
                      }}
                      className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    >
                      <RefreshCw className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                      <span>Refresh All Telemetry</span>
                    </button>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => setCreateOpen(true)}
                className="r360-btn-action inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[11px] font-medium"
              >
                <Plus className="h-3.5 w-3.5" />
                New Incident
              </button>
            </div>
          </header>

          {/* Tier 1: Max 4 Essential Metrics */}
          <NationalKpiStrip
            overview={overview}
            loading={overviewLoading}
            error={overviewError}
            maxCards={4}
            onCardClick={handleKpiClick}
            onRetry={() => {
              void refreshIncidents(includeDemo);
              void loadOverview();
            }}
          />

          {/* Tier 2: Clean Focus Workspace — Map Preview + Immediate Attention */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Left: Clean Map Preview & Active Incident Focus Strip */}
            <div className="r360-panel flex flex-col overflow-hidden rounded-xl lg:col-span-7">
              <div className="relative flex h-[380px] sm:h-[440px] lg:h-[480px]">
                <div className="relative flex-1 overflow-hidden">
                  <Relief360Map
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
                  />
                </div>

                {showFeatureDrawer && (
                  <div className="absolute inset-y-0 right-0 z-30 h-full w-full shrink-0 sm:static sm:w-80">
                    <FeatureDetailPanel
                      feature={selectedFeature}
                      loading={featureLoading}
                      onClose={clearFeature}
                    />
                  </div>
                )}

                {showIncidentDrawer && (
                  <div className="absolute inset-y-0 right-0 z-30 h-full w-full shrink-0 sm:static sm:w-80">
                    <IncidentDetailDrawer
                      incident={selectedMarkerIncident}
                      onClose={() => setSelectedMarkerIncident(null)}
                    />
                  </div>
                )}
              </div>

              {/* Active Incidents Strip below map */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 text-xs">
                <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)] mr-1">
                    Active ({incidents.length})
                  </span>
                  {incidents.slice(0, 3).map((inc) => (
                    <button
                      key={inc.id}
                      type="button"
                      onClick={() => selectIncident(inc.id)}
                      className={`max-w-[190px] truncate rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        activeIncident?.id === inc.id
                          ? 'bg-[#183D2B] text-[#FFFFFF] ring-1 ring-inset ring-[#24563B] dark:bg-[#6866FF] dark:text-[#FFFFFF] dark:ring-[#B8B8FF]/60'
                          : 'border border-[var(--border-subtle)] bg-[var(--bg-panel)] text-[var(--text-secondary)] hover:border-[#24563B] dark:hover:border-[#B8B8FF] hover:text-[var(--text-primary)]'
                      }`}
                    >
                      {inc.name}
                    </button>
                  ))}
                </div>
                <Link
                  to="/mapping"
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--accent-text)] hover:underline"
                >
                  <Layers className="h-3.5 w-3.5" />
                  Open Map Workspace
                  <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </div>

            {/* Right: Critical Alerts & Priority Queue */}
            <div className="lg:col-span-5 lg:h-[530px]">
              <CriticalIntelligencePanel
                intelligence={intelligence}
                loading={intelLoading}
                error={intelError}
                onFocusItem={handleFocusIntelligenceItem}
                onRefresh={() => void loadIntelligence()}
              />
            </div>
          </div>
        </div>
      </div>

      {/* Contextual Slide-Over Drawer: Activity, Operations Snapshot, Situation Report & Timeline */}
      {drawerOpen && (
        <div
          aria-hidden="true"
          onClick={() => setDrawerOpen(false)}
          className="fixed inset-0 z-40 bg-black/45 backdrop-blur-[1px]"
        />
      )}
      <aside
        aria-label="Activity and Situation Reports Drawer"
        className={`r360-panel fixed inset-y-0 right-0 z-50 flex w-full max-w-2xl flex-col border-l shadow-2xl transition-transform duration-200 ${
          drawerOpen ? 'translate-x-0 pointer-events-auto' : 'translate-x-full pointer-events-none'
        }`}
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Operations Stream &amp; Situation Report
            </h2>
            <p className="text-[11px] text-[var(--text-muted)]">
              Real-time events, team readiness snapshot, verified briefs, and imagery timeline
            </p>
          </div>
          <button
            type="button"
            aria-label="Close activity drawer"
            onClick={() => setDrawerOpen(false)}
            className="rounded-md p-1.5 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-4 py-2 text-xs">
          {(
            [
              ['activity', 'Live Activity', Activity],
              ['operations', 'Ops Snapshot', Shield],
              ['sitrep', 'Situation Report', FileText],
              ['timeline', 'Timeline', Clock],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setDrawerTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[11px] font-medium transition-colors ${
                drawerTab === id
                  ? 'bg-[var(--accent-surface)] text-[var(--accent-text)] ring-1 ring-inset ring-[var(--accent-primary)]/30'
                  : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          <div className={drawerTab === 'activity' ? 'block' : 'hidden'}>
            <LiveActivityFeed
              includeDemo={includeDemo}
              incidentId={scopedIncidentId}
              onSelectEvent={(ev) => {
                handleSelectActivityEvent(ev);
                setDrawerOpen(false);
              }}
              onLiveEvents={() => {
                void refreshIncidents();
                void refreshAllCommandCenter();
              }}
            />
          </div>

          <div className={drawerTab === 'operations' ? 'block' : 'hidden'}>
            <EmergencyOperationsPanel
              operations={operations}
              loading={opsLoading}
              error={opsError}
              onRefresh={() => void loadOperations()}
              onFocusCoords={(coords) => {
                setFlyTarget({ center: coords, zoom: 12, key: `team_${Date.now()}` });
                setDrawerOpen(false);
              }}
            />
          </div>

          <div className={drawerTab === 'sitrep' ? 'block' : 'hidden'}>
            <SituationReportPanel
              report={situationReport}
              loading={reportLoading}
              generating={reportGenerating}
              error={reportError}
              onGenerate={() => void handleGenerateSitRep()}
              onMarkReviewed={(id, reviewer) => void handleMarkReportReviewed(id, reviewer)}
            />
          </div>

          <div className={drawerTab === 'timeline' ? 'block' : 'hidden'}>
            <TimelineStrip incidentId={activeIncident?.id} />
          </div>
        </div>
      </aside>

      {/* Create Incident Modal */}
      {createOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Create New Incident"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-3 sm:p-4"
        >
          <form
            onSubmit={handleCreateIncident}
            className="r360-panel max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-xl p-5 text-xs shadow-2xl space-y-3"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">Create Operational Incident</h2>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                Close
              </button>
            </div>

            {createError && <div className="r360-badge-critical rounded-md p-2">{createError}</div>}

            <div>
              <label className="mb-1 block text-[var(--text-secondary)]">Incident Name</label>
              <input
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g., Kaziranga Flood Event"
                className="r360-input w-full rounded-md px-2.5 py-1.5"
              />
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-[var(--text-secondary)]">Hazard Type</label>
                <select
                  value={newHazard}
                  onChange={(e) => setNewHazard(e.target.value)}
                  className="r360-input w-full rounded-md px-2 py-1.5"
                >
                  <option value="flood">Flood</option>
                  <option value="cyclone">Cyclone</option>
                  <option value="landslide">Landslide</option>
                  <option value="earthquake">Earthquake</option>
                  <option value="wildfire">Wildfire</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-[var(--text-secondary)]">State</label>
                <input
                  value={newState}
                  onChange={(e) => setNewState(e.target.value)}
                  className="r360-input w-full rounded-md px-2.5 py-1.5"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-[var(--text-secondary)]">District</label>
                <input
                  value={newDistrict}
                  onChange={(e) => setNewDistrict(e.target.value)}
                  className="r360-input w-full rounded-md px-2.5 py-1.5"
                />
              </div>
              <div>
                <label className="mb-1 block text-[var(--text-secondary)]">Latitude</label>
                <input
                  type="number"
                  step="any"
                  value={newLat}
                  onChange={(e) => setNewLat(e.target.value)}
                  className="r360-input w-full rounded-md px-2.5 py-1.5 font-mono-data"
                />
              </div>
              <div>
                <label className="mb-1 block text-[var(--text-secondary)]">Longitude</label>
                <input
                  type="number"
                  step="any"
                  value={newLon}
                  onChange={(e) => setNewLon(e.target.value)}
                  className="r360-input w-full rounded-md px-2.5 py-1.5 font-mono-data"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="r360-btn-primary rounded-md px-3.5 py-1.5 font-medium disabled:opacity-50"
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
