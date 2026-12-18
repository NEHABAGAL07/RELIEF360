import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { apiClient } from '../api/client';
import type {
  CopilotWorkspaceAction,
  DataAvailability,
  FeatureDetail,
  HealthResponse,
  Incident,
  IncidentSummaryStats,
  MapConfig,
} from '../types/relief360';

export interface PendingMapFocus {
  lon: number;
  lat: number;
  zoom: number;
  label?: string;
  settlementId?: string;
  key: number;
}

export type ReliefDataMode = 'demo' | 'live';

const DATA_MODE_STORAGE_KEY = 'relief360_data_mode';

interface IncidentContextValue {
  health: HealthResponse | null;
  mapConfig: MapConfig | null;
  incidents: Incident[];
  activeIncident: Incident | null;
  summary: IncidentSummaryStats | null;
  availability: DataAvailability | null;
  selectedFeature: FeatureDetail | null;
  featureLoading: boolean;
  loading: boolean;
  error: string | null;
  dataMode?: ReliefDataMode;
  setDataMode?: (mode: ReliefDataMode) => void;
  includeDemo?: boolean;
  setIncludeDemo?: (include: boolean) => void;
  selectIncident: (incidentId: string) => void;
  refreshIncidents: (includeDemoOverride?: boolean) => Promise<void>;
  inspectFeature: (featureType: string, featureId: string) => Promise<void>;
  clearFeature: () => void;
  copilotOpen: boolean;
  setCopilotOpen: (open: boolean) => void;
  pendingMapFocus?: PendingMapFocus | null;
  setPendingMapFocus?: (target: PendingMapFocus | null) => void;
  executeWorkspaceAction?: (
    action: CopilotWorkspaceAction,
    navigate?: (path: string) => void
  ) => void;
}

const IncidentContext = createContext<IncidentContextValue | undefined>(undefined);

export const IncidentProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [mapConfig, setMapConfig] = useState<MapConfig | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [activeIncident, setActiveIncident] = useState<Incident | null>(null);
  const [summary, setSummary] = useState<IncidentSummaryStats | null>(null);
  const [availability, setAvailability] = useState<DataAvailability | null>(null);
  const [selectedFeature, setSelectedFeature] = useState<FeatureDetail | null>(null);
  const [featureLoading, setFeatureLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [dataMode, setDataModeState] = useState<ReliefDataMode>('live');
  const includeDemo = dataMode === 'demo';
  const [pendingMapFocus, setPendingMapFocus] = useState<PendingMapFocus | null>(null);
  const activeIncidentIdRef = useRef<string | undefined>(undefined);
  activeIncidentIdRef.current = activeIncident?.id;

  const loadIncidentDetails = useCallback(async (inc: Incident) => {
    setActiveIncident(inc);
    setSelectedFeature(null);
    try {
      const [sum, avail] = await Promise.all([
        apiClient.getIncidentSummary(inc.id),
        apiClient.getDataAvailability(inc.id),
      ]);
      setSummary(sum);
      setAvailability(avail);
    } catch {
      setSummary(null);
      setAvailability(null);
    }
  }, []);

  const refreshIncidents = useCallback(
    async (includeDemoOverride?: boolean) => {
      const effectiveDemo =
        includeDemoOverride !== undefined ? includeDemoOverride : includeDemo;
      setLoading(true);
      setError(null);
      try {
        const [h, mc, incList] = await Promise.all([
          apiClient.getHealth().catch(() => null),
          apiClient.getMapConfig().catch(() => null),
          apiClient.listIncidents({ page_size: 50, include_demo: effectiveDemo }),
        ]);
        setHealth(h);
        if (mc) setMapConfig(mc);
        setIncidents(incList.items);
        if (effectiveDemo && incList.items.length > 0) {
          const prevId = activeIncidentIdRef.current;
          const current = prevId
            ? incList.items.find((i) => i.id === prevId) || incList.items[0]
            : incList.items[0];
          await loadIncidentDetails(current);
        } else {
          setActiveIncident(null);
          setSummary(null);
          setAvailability(null);
        }
      } catch (err) {
        setHealth(null);
        setError(err instanceof Error ? err.message : 'Unable to reach RELIEF360 backend API.');
      } finally {
        setLoading(false);
      }
    },
    [includeDemo, loadIncidentDetails]
  );

  const setDataMode = useCallback(
    (mode: ReliefDataMode) => {
      const normalized: ReliefDataMode = mode === 'live' ? 'live' : 'demo';
      setDataModeState(normalized);
      try {
        window.localStorage.setItem(DATA_MODE_STORAGE_KEY, normalized);
      } catch {
        // Ignore storage write restriction errors
      }
      if (normalized === 'live') {
        setActiveIncident(null);
        setSummary(null);
        setAvailability(null);
      }
      void refreshIncidents(normalized === 'demo');
    },
    [refreshIncidents]
  );

  const setIncludeDemo = useCallback(
    (include: boolean) => {
      setDataMode(include ? 'demo' : 'live');
    },
    [setDataMode]
  );

  useEffect(() => {
    void refreshIncidents();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selectIncident = useCallback(
    (incidentId: string) => {
      const found = incidents.find((i) => i.id === incidentId);
      if (found) {
        void loadIncidentDetails(found);
      }
    },
    [incidents, loadIncidentDetails]
  );

  const inspectFeature = useCallback(
    async (featureType: string, featureId: string) => {
      if (!activeIncident) return;
      setFeatureLoading(true);
      try {
        const detail = await apiClient.getFeatureDetail(activeIncident.id, featureType, featureId);
        setSelectedFeature(detail);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load feature details');
      } finally {
        setFeatureLoading(false);
      }
    },
    [activeIncident]
  );

  const clearFeature = useCallback(() => setSelectedFeature(null), []);

  const executeWorkspaceAction = useCallback(
    (action: CopilotWorkspaceAction, navigate?: (path: string) => void) => {
      const p = action.params || {};
      if (typeof p.incident_id === 'string' && p.incident_id) {
        selectIncident(p.incident_id);
      }
      if (action.action_type === 'focus_map' || action.action_type === 'highlight_settlement') {
        if (typeof p.lon === 'number' && typeof p.lat === 'number') {
          setPendingMapFocus({
            lon: p.lon,
            lat: p.lat,
            zoom: typeof p.zoom === 'number' ? p.zoom : 12.5,
            label: typeof p.settlement_name === 'string' ? p.settlement_name : action.label,
            settlementId: typeof p.settlement_id === 'string' ? p.settlement_id : undefined,
            key: Date.now(),
          });
        }
        if (typeof p.settlement_id === 'string' && p.settlement_id) {
          void inspectFeature('settlement', p.settlement_id);
        }
        navigate?.('/mapping');
        return;
      }
      if (action.action_type === 'open_report') {
        if (typeof p.pdf_url === 'string' && p.pdf_url) {
          window.open(p.pdf_url, '_blank', 'noopener,noreferrer');
          return;
        }
        navigate?.('/reports');
        return;
      }
      if (typeof p.path === 'string' && p.path) {
        navigate?.(p.path);
      } else if (action.workspace) {
        navigate?.(`/${action.workspace}`);
      }
    },
    [inspectFeature, selectIncident]
  );

  const value = useMemo<IncidentContextValue>(
    () => ({
      health,
      mapConfig,
      incidents,
      activeIncident,
      summary,
      availability,
      selectedFeature,
      featureLoading,
      loading,
      error,
      dataMode,
      setDataMode,
      includeDemo,
      setIncludeDemo,
      selectIncident,
      refreshIncidents,
      inspectFeature,
      clearFeature,
      copilotOpen,
      setCopilotOpen,
      pendingMapFocus,
      setPendingMapFocus,
      executeWorkspaceAction,
    }),
    [
      health,
      mapConfig,
      incidents,
      activeIncident,
      summary,
      availability,
      selectedFeature,
      featureLoading,
      loading,
      error,
      dataMode,
      setDataMode,
      includeDemo,
      setIncludeDemo,
      selectIncident,
      refreshIncidents,
      inspectFeature,
      clearFeature,
      copilotOpen,
      pendingMapFocus,
      executeWorkspaceAction,
    ]
  );

  return <IncidentContext.Provider value={value}>{children}</IncidentContext.Provider>;
};

export function useIncident() {
  const ctx = useContext(IncidentContext);
  if (!ctx) throw new Error('useIncident must be used inside IncidentProvider');
  return ctx;
}
