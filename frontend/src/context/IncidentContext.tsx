import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import type {
  DataAvailability,
  FeatureDetail,
  HealthResponse,
  Incident,
  IncidentSummaryStats,
  MapConfig,
} from '../types/relief360';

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
  includeDemo?: boolean;
  setIncludeDemo?: (include: boolean) => void;
  selectIncident: (incidentId: string) => void;
  refreshIncidents: (includeDemoOverride?: boolean) => Promise<void>;
  inspectFeature: (featureType: string, featureId: string) => Promise<void>;
  clearFeature: () => void;
  copilotOpen: boolean;
  setCopilotOpen: (open: boolean) => void;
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
  const [includeDemo, setIncludeDemoState] = useState(true);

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
        if (incList.items.length > 0) {
          const current = activeIncident
            ? incList.items.find((i) => i.id === activeIncident.id) || incList.items[0]
            : incList.items[0];
          await loadIncidentDetails(current);
        } else {
          setActiveIncident(null);
          setSummary(null);
        }
      } catch (err) {
        setHealth(null);
        setError(err instanceof Error ? err.message : 'Unable to reach RELIEF360 backend API.');
      } finally {
        setLoading(false);
      }
    },
    [activeIncident, includeDemo, loadIncidentDetails]
  );

  const setIncludeDemo = useCallback(
    (include: boolean) => {
      setIncludeDemoState(include);
      void refreshIncidents(include);
    },
    [refreshIncidents]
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

  return (
    <IncidentContext.Provider
      value={{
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
        includeDemo,
        setIncludeDemo,
        selectIncident,
        refreshIncidents,
        inspectFeature,
        clearFeature,
        copilotOpen,
        setCopilotOpen,
      }}
    >
      {children}
    </IncidentContext.Provider>
  );
};

export function useIncident() {
  const ctx = useContext(IncidentContext);
  if (!ctx) throw new Error('useIncident must be used inside IncidentProvider');
  return ctx;
}
