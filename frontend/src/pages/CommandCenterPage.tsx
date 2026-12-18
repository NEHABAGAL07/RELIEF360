import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Activity, ArrowRight, ChevronDown, Layers, Plus, RefreshCw } from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { ProvenanceBadge } from '../components/StatusBadges';
import {
  CommandCenterDrawer,
  type CommandCenterDrawerTab,
} from '../components/command-center/CommandCenterDrawer';
import { CreateIncidentModal } from '../components/command-center/CreateIncidentModal';
import { CriticalIntelligencePanel } from '../components/command-center/CriticalIntelligencePanel';
import { IncidentDetailDrawer } from '../components/command-center/IncidentDetailDrawer';
import { NationalKpiStrip } from '../components/command-center/NationalKpiStrip';
import { useCommandCenterData } from '../components/command-center/useCommandCenterData';
import type { KpiCard, NationalIncidentMarkerDetail } from '../types/relief360';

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

  const [localIncludeDemo, setLocalIncludeDemo] = useState(true);
  const includeDemo =
    typeof ctxSetIncludeDemo === 'function' ? (ctxIncludeDemo ?? true) : localIncludeDemo;
  const setIncludeDemo = (val: boolean) => {
    setLocalIncludeDemo(val);
    if (typeof ctxSetIncludeDemo === 'function') {
      ctxSetIncludeDemo(val);
    }
  };

  const [selectedMarkerIncident, setSelectedMarkerIncident] =
    useState<NationalIncidentMarkerDetail | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState<CommandCenterDrawerTab>('activity');
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);

  const data = useCommandCenterData({
    activeIncident,
    includeDemo,
    selectIncident,
    refreshIncidents,
  });

  const handleKpiClick = (card: KpiCard) => {
    if (card.detail_route) {
      navigate(card.detail_route);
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
                  {activeIncident
                    ? activeIncident.name
                    : contextLoading
                      ? 'Loading Monitor...'
                      : 'Operational Monitor'}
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
                      {summary?.settlements_isolated !== null &&
                      summary?.settlements_isolated !== undefined
                        ? `${summary.settlements_isolated} of ${summary.settlements_total}`
                        : 'Not analyzed'}
                    </span>
                    {' · '}Exposed population{' '}
                    <span className="font-mono-data font-medium text-[var(--text-secondary)]">
                      {summary?.population_exposed !== null &&
                      summary?.population_exposed !== undefined
                        ? summary.population_exposed.toLocaleString()
                        : 'Unavailable'}
                    </span>
                  </>
                ) : (
                  contextError ||
                  'National disaster monitoring, active incidents, and immediate escalations.'
                )}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <div className="flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => data.setScopeMode('national')}
                  className={`rounded-md px-3 py-1 font-medium transition-colors ${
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
                  onClick={() => data.setScopeMode('incident')}
                  className={`rounded-md px-3 py-1 font-medium transition-colors disabled:opacity-40 ${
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
                        void data.refreshAllCommandCenter();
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
            overview={data.overview}
            loading={data.overviewLoading}
            error={data.overviewError}
            maxCards={4}
            onCardClick={handleKpiClick}
            onRetry={() => {
              void refreshIncidents(includeDemo);
              void data.loadOverview();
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
                    nationalMapData={data.mapLayers}
                    mapLoading={data.mapLoading}
                    onRefreshMap={() => void data.loadMapLayers()}
                    flyToTarget={data.flyTarget}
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
            </div>

            {/* Right: Critical Alerts & Priority Queue */}
            <div className="lg:col-span-5 lg:h-[530px]">
              <CriticalIntelligencePanel
                intelligence={data.intelligence}
                loading={data.intelLoading}
                error={data.intelError}
                onFocusItem={data.handleFocusIntelligenceItem}
                onRefresh={() => void data.loadIntelligence()}
              />
            </div>
          </div>
        </div>
      </div>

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

      <CreateIncidentModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onSubmitIncident={data.handleCreateIncidentSubmit}
      />
    </div>
  );
};
