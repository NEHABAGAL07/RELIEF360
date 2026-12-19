import React, { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Activity, Layers, Plus, RefreshCw } from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import { CreateIncidentModal } from '../components/command-center/CreateIncidentModal';
import { CriticalIntelligencePanel } from '../components/command-center/CriticalIntelligencePanel';
import { EmergencyOperationsPanel } from '../components/command-center/EmergencyOperationsPanel';
import { IncidentDetailDrawer } from '../components/command-center/IncidentDetailDrawer';
import { LiveActivityFeed } from '../components/command-center/LiveActivityFeed';
import { KPI_ICONS } from '../components/command-center/NationalKpiStrip';
import { useCommandCenterData } from '../components/command-center/useCommandCenterData';
import { OperationalMetricCard } from '../components/ui/OperationalMetricCard';
import type { KpiCard, NationalIncidentMarkerDetail } from '../types/relief360';
import { deriveDashboardKpis, deriveOperationalStatus } from '../utils/operationalStatus';

export const DashboardPage: React.FC = () => {
  const {
    health,
    incidents,
    activeIncident,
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
    dataMode !== undefined ? dataMode === 'demo' : (ctxIncludeDemo ?? false);

  const [selectedMarkerIncident, setSelectedMarkerIncident] =
    useState<NationalIncidentMarkerDetail | null>(null);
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

  const emergencyKpis = useMemo(
    () =>
      deriveDashboardKpis({
        overview: data.overview,
        intelligence: data.intelligence,
        operations: data.operations,
      }),
    [data.overview, data.intelligence, data.operations]
  );

  const handleCardClick = (card: KpiCard) => {
    if (card.detail_route) {
      navigate(card.detail_route);
    }
  };

  const showFeatureDrawer = Boolean(selectedFeature || featureLoading);
  const showIncidentDrawer = !showFeatureDrawer && Boolean(selectedMarkerIncident);

  return (
    <div className="r360-scroll-contain flex h-full w-full flex-col overflow-y-auto bg-[var(--bg-canvas)]">
      <div className="mx-auto w-full max-w-[1440px] space-y-5 px-4 py-5 sm:px-6 lg:px-8">
        {/* Clean Dashboard Header */}
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-lg font-semibold tracking-tight text-[var(--text-primary)] sm:text-xl">
                Operations Dashboard
              </h1>
              <span
                className={`inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${opStatus.badgeClass}`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${opStatus.dotClass}`} />
                {opStatus.label}
              </span>
              {data.overview?.data_scope.has_demo_data && <ProvenanceBadge isDemo />}
            </div>
            <p className="text-xs text-[var(--text-muted)]">
              <span>{opStatus.detail}</span>
              {data.overview?.last_updated && (
                <span className="font-mono-data">
                  {' · '}Synced {new Date(data.overview.last_updated).toLocaleTimeString()}
                </span>
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => {
                void refreshIncidents();
                void data.refreshAllCommandCenter();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[#24563B] hover:text-[var(--text-primary)]"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${
                  data.overviewLoading || data.mapLoading ? 'animate-spin' : ''
                }`}
              />
              <span>Refresh</span>
            </button>

            <Link
              to="/command"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-3 py-1.5 text-[11px] font-medium text-[var(--text-primary)] hover:border-[#24563B]"
            >
              <Activity className="h-3.5 w-3.5 text-[#24563B] dark:text-[#A5AAA6]" />
              <span>Command Center</span>
            </Link>

            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="r360-btn-action inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[11px] font-medium"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>New Incident</span>
            </button>
          </div>
        </header>

        {/* B. Emergency Overview (5 Essential KPIs) */}
        <section aria-label="Emergency Overview" className="space-y-2.5">
          <div className="flex items-center justify-between text-[11px] text-[var(--text-muted)]">
            <span className="font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Emergency Overview
            </span>
            <span className="font-mono-data text-[10px]">
              {includeDemo ? 'Archive / Ops DB Scope' : 'Live Telemetry Scope'}
            </span>
          </div>

          {data.overviewError ? (
            <div className="r360-badge-critical flex items-center justify-between gap-3 rounded-lg px-4 py-3 text-xs">
              <EmptyOrUnavailableState
                title="Emergency Overview Unavailable"
                description={data.overviewError}
                tone="error"
              />
              <button
                type="button"
                onClick={() => {
                  void refreshIncidents(includeDemo);
                  void data.refreshAllCommandCenter();
                }}
                className="r360-badge-critical shrink-0 rounded-md px-3 py-1.5 text-xs font-medium hover:opacity-85"
              >
                Retry
              </button>
            </div>
          ) : data.overviewLoading && !data.overview ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {Array.from({ length: 5 }).map((_, idx) => (
                <div key={idx} className="r360-panel h-24 animate-pulse rounded-xl p-3.5">
                  <div className="h-3 w-24 rounded bg-[var(--bg-muted)]" />
                  <div className="mt-3 h-6 w-14 rounded bg-[var(--bg-muted)]" />
                </div>
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {emergencyKpis.map((card) => (
                <OperationalMetricCard
                  key={card.id}
                  card={card}
                  compact
                  icon={
                    KPI_ICONS[card.id] || (
                      <Activity className="h-4 w-4 shrink-0 text-[var(--accent-text)]" />
                    )
                  }
                  onClick={handleCardClick}
                />
              ))}
            </div>
          )}
        </section>

        {/* C. Live Disaster Situation Map + D. Priority Alerts */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <section
            aria-label="Live Disaster Situation"
            className="r360-panel flex flex-col overflow-hidden rounded-xl lg:col-span-7"
          >
            <div className="relative flex h-[380px] sm:h-[430px] lg:h-[460px]">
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

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 text-xs">
              <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                <span className="mr-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Incidents ({incidents.length})
                </span>
                {incidents.slice(0, 3).map((inc) => (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => selectIncident(inc.id)}
                    className={`max-w-[180px] truncate rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      activeIncident?.id === inc.id
                        ? 'bg-[#183D2B] text-[#FFFFFF]'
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
                <span>Map Workspace</span>
              </Link>
            </div>
          </section>

          <div className="lg:col-span-5 lg:h-[505px]">
            <CriticalIntelligencePanel
              intelligence={data.intelligence}
              loading={data.intelLoading}
              error={data.intelError}
              onFocusItem={data.handleFocusIntelligenceItem}
              onRefresh={() => void data.loadIntelligence()}
            />
          </div>
        </div>

        {/* E. Response Overview + F. Recent Activity */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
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
            <LiveActivityFeed
              embedded
              includeDemo={includeDemo}
              incidentId={data.scopedIncidentId}
              onSelectEvent={data.handleSelectActivityEvent}
              onLiveEvents={() => {
                void refreshIncidents();
                void data.refreshAllCommandCenter();
              }}
            />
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

