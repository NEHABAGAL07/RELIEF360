import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, Flag, Package, RefreshCw, Route as RouteIcon } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import {
  FieldReportsTab,
  MissionsTab,
} from '../components/operations/MissionsAndFieldTab';
import {
  DispatchMissionModal,
  FieldConfirmationModal,
} from '../components/operations/RescueModals';
import { RoutingAndPriorityTab } from '../components/operations/RoutingAndPriorityTab';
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

  const handleUpdateMissionStatus = async (missionId: string, nextStatus: string) => {
    if (!activeIncident) return;
    try {
      await apiClient.updateMission(activeIncident.id, missionId, { status: nextStatus });
      setNotice(`Mission updated -> ${nextStatus}.`);
      await loadAll();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Mission update failed.');
    }
  };

  const handleCreateMissionSubmit = async (e: React.FormEvent) => {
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
      setMissionModalOpen(false);
      setNotice('Rescue mission dispatched.');
      await loadAll();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Mission creation failed.');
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
            <RoutingAndPriorityTab
              settlements={settlements}
              routes={routes}
              priorities={priorities}
              originId={originId}
              destId={destId}
              setOriginId={setOriginId}
              setDestId={setDestId}
              onComputeRoute={() => void handleComputeRoute()}
            />
          ) : tab === 'missions' ? (
            <MissionsTab
              missions={missions}
              onOpenMissionModal={() => setMissionModalOpen(true)}
              onUpdateMissionStatus={(id, status) => void handleUpdateMissionStatus(id, status)}
            />
          ) : (
            <FieldReportsTab
              fieldReports={fieldReports}
              onOpenFieldModal={() => setFieldModalOpen(true)}
            />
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

      <DispatchMissionModal
        open={missionModalOpen && Boolean(activeIncident)}
        newMissionTitle={newMissionTitle}
        setNewMissionTitle={setNewMissionTitle}
        onClose={() => setMissionModalOpen(false)}
        onSubmit={(e) => void handleCreateMissionSubmit(e)}
      />

      <FieldConfirmationModal
        open={fieldModalOpen && Boolean(activeIncident)}
        reporterName={reporterName}
        setReporterName={setReporterName}
        reportType={reportType}
        setReportType={setReportType}
        opStatus={opStatus}
        setOpStatus={setOpStatus}
        targetType={targetType}
        setTargetType={setTargetType}
        targetId={targetId}
        setTargetId={setTargetId}
        reportSummary={reportSummary}
        setReportSummary={setReportSummary}
        onClose={() => setFieldModalOpen(false)}
        onSubmit={(e) => void handleFieldReportSubmit(e)}
      />
    </div>
  );
};
