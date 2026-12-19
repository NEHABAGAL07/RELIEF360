import React, { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  Clock,
  Layers,
  Plus,
  RefreshCw,
} from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { ProvenanceBadge } from '../components/StatusBadges';
import { AiIntelligencePanel } from '../components/command-center/AiIntelligencePanel';
import {
  CommandCenterDrawer,
  type CommandCenterDrawerTab,
} from '../components/command-center/CommandCenterDrawer';
import { CreateIncidentModal } from '../components/command-center/CreateIncidentModal';
import { CriticalIncidentPanel } from '../components/command-center/CriticalIncidentPanel';
import { EmergencyOperationsPanel } from '../components/command-center/EmergencyOperationsPanel';
import { IncidentDetailDrawer } from '../components/command-center/IncidentDetailDrawer';
import { NationalKpiStrip } from '../components/command-center/NationalKpiStrip';
import { useCommandCenterData } from '../components/command-center/useCommandCenterData';
import type { KpiCard, NationalIncidentMarkerDetail } from '../types/relief360';
import {
  deriveOperationalStatus,
  selectPrimaryCriticalIncident,
} from '../utils/operationalStatus';

export const CommandCenterPage: React.FC = () => {
  const {
    health,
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
    dataMode,
  } = useIncident();
  const navigate = useNavigate();

  const includeDemo =
    dataMode !== undefined ? dataMode === 'demo' : (ctxIncludeDemo ?? true);

  const [selectedMarkerIncident, setSelectedMarkerIncident] =
    useState<NationalIncidentMarkerDetail | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState<CommandCenterDrawerTab>('sitrep');
  const [createOpen, setCreateOpen] = useState(false);

  const data = useCommandCenterData({
    activeIncident,
    includeDemo,
    selectIncident,
    refreshIncidents,
  });

  const opStatus = useMemo(
    () =>
      deriveOperationalStatus({
        health,
        overview: data.overview,
        intelligence: data.intelligence,
        incidents,
        loading: contextLoading || data.overviewLoading,
        error: data.overviewError ?? contextError,
      }),
    [health, data.overview, data.intelligence, incidents, contextLoading, data.overviewLoading, data.overviewError, contextError]
  );

  const criticalFocus = useMemo(
    () =>
      selectPrimaryCriticalIncident({
        activeIncident,
        incidents,
        summary,
        intelligence: data.intelligence,
        mapLayers: data.mapLayers,
      }),
    [activeIncident, incidents, summary, data.intelligence, data.mapLayers]
  );

  const handleKpiClick = (card: KpiCard) => {
    if (card.detail_route) {
      navigate(card.detail_route);
    }
  };

  const returnToNationalOverview = () => {
    data.setScopeMode('national');
    setSelectedMarkerIncident(null);
    clearFeature();
    data.setFlyTarget({ center: [78.9629, 22.5937], zoom: 5, key: `overview_${Date.now()}` });
  };

  const focusIncidentOnMap = (
    bbox?: [number, number, number, number] | null,
    centroid?: [number, number] | null,
    keyPrefix: string = 'inc'
  ) => {
    if (bbox && bbox.length === 4) {
      data.setFlyTarget({ bbox, key: `${keyPrefix}_${Date.now()}` });
    } else if (centroid && centroid.length === 2) {
      data.setFlyTarget({ center: centroid, zoom: 10, key: `${keyPrefix}_${Date.now()}` });
    }
  };

  const showFeatureDrawer = Boolean(selectedFeature || featureLoading);
  const showIncidentDrawer = !showFeatureDrawer && Boolean(selectedMarkerIncident);

  const teamsDeployed = data.operations?.rescue_teams?.deployed ?? 0;
  const teamsTotal = data.operations?.rescue_teams?.total_registered ?? 0;
  const pendingReq = data.operations?.rescue_requests?.pending ?? 0;

  return (
    <div className="relative flex h-full w-full flex-col overflow-hidden bg-[var(--bg-canvas)]">
      <div className="r360-scroll-contain flex-1 overflow-y-auto px-3 py-3 sm:px-4 lg:px-5">
        <div className="mx-auto w-full max-w-[1760px] space-y-4">
          {/* A. Operational Header */}
          <header className="flex flex-wrap items-center justify-between gap-2.5 border-b border-[var(--border-subtle)] pb-2.5">
            <div className="min-w-0 flex-1 space-y-0.5">
              <div className="flex min-w-0 flex-wrap items-center gap-2">
                <h1 className="truncate text-base font-semibold tracking-tight text-[var(--text-primary)] sm:text-lg">
                  {activeIncident
                    ? activeIncident.name
                    : contextLoading
                      ? 'Loading Command Center...'
                      : 'Emergency Command Center'}
                </h1>
                <span
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${opStatus.badgeClass}`}
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${opStatus.dotClass}`} />
                  {opStatus.label}
                </span>
                {activeIncident && (
                  <span className="shrink-0">
                    <ProvenanceBadge
                      isDemo={activeIncident.is_demo}
                      mode={activeIncident.mode}
                      dataRole={activeIncident.data_role}
                    />
                  </span>
                )}
              </div>

              <div
                className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-[var(--text-muted)]"
                title={
                  activeIncident
                    ? `Flood extent: ${
                        summary?.flood_area_km2 !== null && summary?.flood_area_km2 !== undefined
                          ? `${summary.flood_area_km2} km²`
                          : 'Not analyzed'
                      } · Isolated settlements: ${
                        summary?.settlements_isolated !== null &&
                        summary?.settlements_isolated !== undefined
                          ? `${summary.settlements_isolated} of ${summary.settlements_total}`
                          : 'Not analyzed'
                      } · Exposed population: ${
                        summary?.population_exposed !== null &&
                        summary?.population_exposed !== undefined
                          ? summary.population_exposed.toLocaleString()
                          : 'Unavailable'
                      }`
                    : undefined
                }
              >
                {activeIncident ? (
                  <span>
                    Flood{' '}
                    <span className="font-mono-data font-medium text-[var(--text-secondary)]">
                      {summary?.flood_area_km2 !== null && summary?.flood_area_km2 !== undefined
                        ? `${summary.flood_area_km2} km²`
                        : 'N/A'}
                    </span>
                    {' · '}Isolated{' '}
                    <span className="font-mono-data font-medium text-[var(--text-secondary)]">
                      {summary?.settlements_isolated !== null &&
                      summary?.settlements_isolated !== undefined
                        ? `${summary.settlements_isolated}/${summary.settlements_total}`
                        : 'N/A'}
                    </span>
                    {' · '}Pop.{' '}
                    <span className="font-mono-data font-medium text-[var(--text-secondary)]">
                      {summary?.population_exposed !== null &&
                      summary?.population_exposed !== undefined
                        ? summary.population_exposed.toLocaleString()
                        : 'Unavailable'}
                    </span>
                  </span>
                ) : (
                  <span>
                    {contextError ||
                      'Centralized situational awareness, satellite intelligence, and response dispatch.'}
                  </span>
                )}

                {data.overview?.last_updated && (
                  <span className="inline-flex items-center gap-1 font-mono-data">
                    <Clock className="h-3 w-3" />
                    Synced {new Date(data.overview.last_updated).toLocaleTimeString()}
                  </span>
                )}

                {data.operations && (
                  <span className="font-mono-data text-[var(--text-secondary)]">
                    Response: {teamsDeployed}/{teamsTotal} teams deployed · {pendingReq} pending
                  </span>
                )}
              </div>
            </div>

            <div
              aria-label="Command Center controls"
              className="flex min-w-0 flex-wrap items-center gap-2 text-xs sm:shrink-0 sm:justify-end"
            >
              <div className="flex items-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={returnToNationalOverview}
                  className={`whitespace-nowrap rounded-md px-3 py-1 font-medium transition-colors ${
                    data.scopeMode === 'national'
                      ? 'bg-[var(--bg-panel)] text-[var(--text-primary)] shadow-sm'
                      : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  National
                </button>
                <button
                  type="button"
                  disabled={!activeIncident}
                  onClick={() => {
                    data.setScopeMode('incident');
                    focusIncidentOnMap(activeIncident?.bbox, activeIncident?.centroid, 'scope');
                  }}
                  className={`whitespace-nowrap rounded-md px-3 py-1 font-medium transition-colors disabled:opacity-40 ${
                    data.scopeMode === 'incident'
                      ? 'bg-[var(--bg-panel)] text-[var(--text-primary)] shadow-sm'
                      : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  Selected Incident
                </button>
              </div>

              <button
                type="button"
                aria-expanded={drawerOpen}
                onClick={() => {
                  setDrawerOpen((prev) => {
                    if (!prev) setDrawerTab('activity');
                    return !prev;
                  });
                }}
                className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border px-3 py-1.5 text-[11px] font-medium transition-colors ${
                  drawerOpen
                    ? 'border-[#24563B] bg-[#183D2B] text-[#FFFFFF]'
                    : 'border-[var(--border-subtle)] bg-[var(--bg-panel)] text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--text-primary)]'
                }`}
              >
                <Activity
                  className={`h-3.5 w-3.5 ${
                    drawerOpen ? 'text-[#FFFFFF]' : 'text-[var(--accent-text)]'
                  }`}
                />
                <span>Activity &amp; SitRep</span>
              </button>

              <button
                type="button"
                onClick={() => {
                  void refreshIncidents();
                  void data.refreshAllCommandCenter();
                }}
                aria-label="Refresh command center telemetry"
                className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${
                    data.overviewLoading || data.mapLoading ? 'animate-spin' : ''
                  }`}
                />
                <span className="hidden sm:inline">Sync</span>
              </button>

              <button
                type="button"
                onClick={() => setCreateOpen(true)}
                className="r360-btn-action inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-[11px] font-medium"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>New Incident</span>
              </button>
            </div>
          </header>

          {/* Two-Column Operational Workspace: Live Disaster Map on Left; KPIs + Critical Focus or Activity & SitRep Workspace on Right */}
          <div
            className={`grid grid-cols-1 gap-4 lg:items-stretch ${
              drawerOpen
                ? 'md:grid-cols-[minmax(0,1.18fr)_minmax(320px,1fr)] lg:grid-cols-[minmax(0,1.48fr)_minmax(360px,1fr)] xl:grid-cols-[minmax(0,1.58fr)_minmax(420px,1fr)]'
                : 'lg:grid-cols-[minmax(0,1.95fr)_minmax(320px,1fr)] xl:grid-cols-[minmax(0,2.15fr)_minmax(360px,1fr)]'
            }`}
          >
            {/* LEFT COLUMN: Dominant Live Disaster Map (Leaflet, stacking-isolated) */}
            <section
              aria-label="Main Intelligence Map"
              className="r360-panel relative isolate z-0 flex min-w-0 min-h-0 flex-col overflow-hidden rounded-xl"
            >
              <div className="relative flex min-h-[420px] min-w-0 flex-1 overflow-hidden sm:min-h-[500px] lg:min-h-[610px]">
                <div className="relative min-w-0 min-h-0 flex-1 overflow-hidden">
                  <Relief360Map
                    heightClass="h-full"
                    commandCenterMode
                    hasSelectedIncident={
                      data.scopeMode === 'incident' || Boolean(selectedMarkerIncident)
                    }
                    onReturnToOverview={returnToNationalOverview}
                    nationalMapData={data.mapLayers}
                    mapLoading={data.mapLoading}
                    onRefreshMap={() => void data.loadMapLayers()}
                    flyToTarget={data.flyTarget}
                    onSelectNationalIncident={(incId) => {
                      selectIncident(incId);
                      data.setScopeMode('incident');
                    }}
                    onSelectIncidentDetail={(detail) => {
                      clearFeature();
                      setSelectedMarkerIncident(detail);
                      if (detail) {
                        data.setScopeMode('incident');
                        focusIncidentOnMap(detail.bbox, detail.coordinates, `marker_${detail.id}`);
                      }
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

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs">
                <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                  <span className="mr-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Active ({incidents.length})
                  </span>
                  {incidents.slice(0, 3).map((inc) => (
                    <button
                      key={inc.id}
                      type="button"
                      onClick={() => {
                        selectIncident(inc.id);
                        data.setScopeMode('incident');
                        focusIncidentOnMap(inc.bbox, inc.centroid, `inc_${inc.id}`);
                      }}
                      className={`max-w-[190px] truncate rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        activeIncident?.id === inc.id
                          ? 'bg-[#183D2B] text-[#FFFFFF] ring-1 ring-inset ring-[#24563B]'
                          : 'border border-[var(--border-subtle)] bg-[var(--bg-panel)] text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]'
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
            </section>

            {/* RIGHT COLUMN: Integrated Activity & SitRep Workspace (when open) or 2x2 KPIs + Critical Incident Focus */}
            <div
              className={`flex min-w-0 min-h-0 flex-col gap-3.5 ${
                drawerOpen ? 'md:h-[546px] lg:h-[656px]' : ''
              }`}
            >
              {drawerOpen ? (
                <CommandCenterDrawer
                  open={drawerOpen}
                  onClose={() => setDrawerOpen(false)}
                  drawerTab={drawerTab}
                  setDrawerTab={setDrawerTab}
                  includeDemo={includeDemo}
                  scopedIncidentId={data.scopedIncidentId}
                  activeIncidentId={activeIncident?.id}
                  onSelectActivityEvent={data.handleSelectActivityEvent}
                  onLiveEventsRefresh={() => {
                    void refreshIncidents();
                    void data.refreshAllCommandCenter();
                  }}
                  operations={data.operations}
                  opsLoading={data.opsLoading}
                  opsError={data.opsError}
                  onRefreshOperations={() => void data.loadOperations()}
                  onFocusCoords={(coords) =>
                    data.setFlyTarget({ center: coords, zoom: 12, key: `team_${Date.now()}` })
                  }
                  situationReport={data.situationReport}
                  reportLoading={data.reportLoading}
                  reportGenerating={data.reportGenerating}
                  reportError={data.reportError}
                  onGenerateSitRep={() => void data.handleGenerateSitRep()}
                  onMarkReviewed={(id, reviewer) => void data.handleMarkReportReviewed(id, reviewer)}
                />
              ) : (
                <>
                  <NationalKpiStrip
                    overview={data.overview}
                    loading={data.overviewLoading}
                    error={data.overviewError}
                    maxCards={4}
                    compactGrid
                    onCardClick={handleKpiClick}
                    onRetry={() => {
                      void refreshIncidents(includeDemo);
                      void data.refreshAllCommandCenter();
                    }}
                  />

                  <div className="min-h-0 flex-1">
                    <CriticalIncidentPanel
                      focus={criticalFocus}
                      incidents={incidents}
                      activeIncidentId={activeIncident?.id}
                      loading={contextLoading}
                      onSelectIncident={(incId) => {
                        selectIncident(incId);
                        data.setScopeMode('incident');
                        const found = incidents.find((i) => i.id === incId);
                        if (found) focusIncidentOnMap(found.bbox, found.centroid, `panel_${incId}`);
                      }}
                      onFlyToIncident={(coords) =>
                        data.setFlyTarget({ center: coords, zoom: 11, key: `crit_${Date.now()}` })
                      }
                    />
                  </div>
                </>
              )}
            </div>
          </div>

          {/* Secondary Operational & AI Intelligence Row */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <EmergencyOperationsPanel
                embedded
                operations={data.operations}
                loading={data.opsLoading}
                error={data.opsError}
                onRefresh={() => void data.loadOperations()}
                onFocusCoords={(coords) =>
                  data.setFlyTarget({ center: coords, zoom: 12, key: `team_${Date.now()}` })
                }
              />
            </div>

            <div className="lg:col-span-6">
              <AiIntelligencePanel
                intelligence={data.intelligence}
                intelLoading={data.intelLoading}
                intelError={data.intelError}
                situationReport={data.situationReport}
                reportLoading={data.reportLoading}
                reportGenerating={data.reportGenerating}
                satelliteSummary={data.overview?.last_satellite_observation}
                onFocusItem={data.handleFocusIntelligenceItem}
                onRefreshIntel={() => void data.loadIntelligence()}
                onGenerateSitRep={() => void data.handleGenerateSitRep()}
                onApproveSitRep={(id, reviewer) => void data.handleMarkReportReviewed(id, reviewer)}
                onOpenFullReport={() => {
                  setDrawerTab('sitrep');
                  setDrawerOpen(true);
                }}
              />
            </div>
          </div>
        </div>
      </div>

      <CreateIncidentModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onSubmitIncident={data.handleCreateIncidentSubmit}
      />
    </div>
  );
};
