import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '../../api/client';
import type {
  ActivityEvent,
  CommandCenterMapLayersResponse,
  CriticalIntelligenceResponse,
  Incident,
  IntelligenceItem,
  NationalOverviewResponse,
  OperationsStatusResponse,
  SituationReportResponse,
} from '../../types/relief360';

interface UseCommandCenterDataParams {
  activeIncident: Incident | null;
  includeDemo: boolean;
  selectIncident: (id: string) => void;
  refreshIncidents: (includeDemo?: boolean) => Promise<void>;
}

export function useCommandCenterData({
  activeIncident,
  includeDemo,
  selectIncident,
  refreshIncidents,
}: UseCommandCenterDataParams) {
  const [scopeMode, setScopeMode] = useState<'national' | 'incident'>('national');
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

  const [flyTarget, setFlyTarget] = useState<{
    center?: [number, number];
    zoom?: number;
    bbox?: [number, number, number, number];
    key?: string | number;
  } | null>(null);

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
      setScopeMode('incident');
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
      setScopeMode('incident');
    }
    if (ev.coordinates && ev.coordinates.length === 2) {
      setFlyTarget({ center: ev.coordinates, zoom: 11, key: `${ev.id}_${Date.now()}` });
    }
  };

  const handleCreateIncidentSubmit = async (payload: {
    name: string;
    hazard_type: string;
    state?: string;
    district?: string;
    lat: number;
    lon: number;
  }) => {
    await apiClient.createIncident({
      ...payload,
      mode: 'active',
      source_organization: 'Operator Console Entry',
    });
    await Promise.all([refreshIncidents(), refreshAllCommandCenter()]);
  };

  return {
    scopeMode,
    setScopeMode,
    scopedIncidentId,
    overview,
    overviewLoading,
    overviewError,
    mapLayers,
    mapLoading,
    intelligence,
    intelLoading,
    intelError,
    operations,
    opsLoading,
    opsError,
    situationReport,
    reportLoading,
    reportGenerating,
    reportError,
    flyTarget,
    setFlyTarget,
    loadOverview,
    loadMapLayers,
    loadIntelligence,
    loadOperations,
    refreshAllCommandCenter,
    handleGenerateSitRep,
    handleMarkReportReviewed,
    handleFocusIntelligenceItem,
    handleSelectActivityEvent,
    handleCreateIncidentSubmit,
  };
}
