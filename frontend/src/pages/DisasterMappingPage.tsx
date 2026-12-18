import React, { useCallback, useEffect, useState } from 'react';
import type { Geometry } from 'geojson';
import {
  Calendar,
  Clock,
  Download,
  Layers,
  MapPin,
  Play,
  PlusCircle,
  Satellite,
  Search,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { ProvenanceBadge } from '../components/StatusBadges';
import { TimelineStrip } from '../components/TimelineStrip';
import { BrandLoadingScreen } from '../components/brand';
import { ModuleHeader } from '../components/ui';
import type { AoiRecord, SatelliteScene } from '../types/relief360';

const INDIA_REGIONS: { label: string; center: [number, number]; zoom: number }[] = [
  { label: 'India Overview', center: [78.9629, 22.5937], zoom: 4.3 },
  { label: 'Assam (Brahmaputra)', center: [92.125, 26.205], zoom: 10.8 },
  { label: 'Bihar (Kosi Basin)', center: [86.85, 26.15], zoom: 9.5 },
  { label: 'Kerala (Wayanad)', center: [76.13, 11.68], zoom: 10.5 },
  { label: 'Mumbai MMR', center: [72.88, 19.08], zoom: 10.8 },
  { label: 'Uttarakhand (Chamoli)', center: [79.56, 30.4], zoom: 10.2 },
];

export const DisasterMappingPage: React.FC = () => {
  const {
    activeIncident,
    selectedFeature,
    featureLoading,
    clearFeature,
    pendingMapFocus,
    setPendingMapFocus,
  } = useIncident();

  const [aois, setAois] = useState<AoiRecord[]>([]);
  const [preDate, setPreDate] = useState('2024-06-20');
  const [postDate, setPostDate] = useState('2024-07-15');
  const [flyTarget, setFlyTarget] = useState<{
    center: [number, number];
    zoom: number;
    key: number;
  } | null>(null);
  const [aoiNotice, setAoiNotice] = useState<string | null>(null);
  const [satStatus, setSatStatus] = useState<Record<string, any> | null>(null);
  const [scenes, setScenes] = useState<SatelliteScene[]>([]);
  const [satLoading, setSatLoading] = useState(false);
  const [satNotice, setSatNotice] = useState<string | null>(null);
  const [floodProgression, setFloodProgression] = useState<Array<Record<string, unknown>>>([]);

  // Map-first overlay toggles instead of pinned sidebar shrinking map canvas
  const [satDrawerOpen, setSatDrawerOpen] = useState(false);
  const [timelineOpen, setTimelineOpen] = useState(false);

  const loadAois = useCallback(async () => {
    if (!activeIncident) {
      setAois([]);
      return;
    }
    try {
      const data = await apiClient.listAois(activeIncident.id);
      setAois(data);
    } catch {
      setAois([]);
    }
  }, [activeIncident]);

  const loadSatelliteData = useCallback(async () => {
    try {
      const status = await apiClient.getSatelliteStatus();
      setSatStatus(status);
    } catch {
      setSatStatus(null);
    }
    if (!activeIncident) {
      setScenes([]);
      setFloodProgression([]);
      return;
    }
    try {
      const [sceneList, progression] = await Promise.all([
        apiClient.listIncidentScenes(activeIncident.id),
        apiClient.getFloodProgression(activeIncident.id),
      ]);
      setScenes((sceneList as unknown as SatelliteScene[]) || []);
      setFloodProgression(
        ((progression as { progression?: Array<Record<string, unknown>> })?.progression) || []
      );
    } catch {
      setScenes([]);
    }
  }, [activeIncident]);

  useEffect(() => {
    void loadAois();
    void loadSatelliteData();
  }, [loadAois, loadSatelliteData]);

  useEffect(() => {
    if (!pendingMapFocus) return;
    setFlyTarget({
      center: [pendingMapFocus.lon, pendingMapFocus.lat],
      zoom: pendingMapFocus.zoom,
      key: pendingMapFocus.key,
    });
    if (pendingMapFocus.label) {
      setAoiNotice(`Copilot Map Focus: ${pendingMapFocus.label}`);
    }
    setPendingMapFocus?.(null);
  }, [pendingMapFocus, setPendingMapFocus]);

  const handleDiscoverScenes = async () => {
    if (!activeIncident) return;
    setSatLoading(true);
    setSatNotice(null);
    setSatDrawerOpen(true);
    try {
      const res = await apiClient.discoverAndSaveScenes(activeIncident.id, {
        start_date: `${preDate}T00:00:00Z`,
        end_date: `${postDate}T23:59:59Z`,
        role: 'post_event',
        limit: 10,
      });
      await loadSatelliteData();
      setSatNotice(
        res.error
          ? String(res.error)
          : `CDSE search returned ${res.total_matched ?? 0} Sentinel-1 products (${res.saved_count ?? 0} saved).`
      );
    } catch (err) {
      setSatNotice(err instanceof Error ? err.message : 'Satellite discovery failed.');
    } finally {
      setSatLoading(false);
    }
  };

  const handleRunFloodCheck = async () => {
    if (!activeIncident) return;
    setSatLoading(true);
    setSatNotice(null);
    setSatDrawerOpen(true);
    try {
      const res = await apiClient.analyzeFlood(activeIncident.id, { mode: 'auto' });
      await loadSatelliteData();
      const status = String(res.status || res.mode || 'completed');
      const notice = res.message || res.error || res.notice;
      setSatNotice(notice ? String(notice) : `Flood pipeline status: ${status}`);
    } catch (err) {
      setSatNotice(err instanceof Error ? err.message : 'Flood analysis check failed.');
    } finally {
      setSatLoading(false);
    }
  };

  const handleAoiDrawn = async (geometry: Geometry) => {
    if (!activeIncident) return;
    setAoiNotice('Saving AOI to PostGIS...');
    try {
      const created = await apiClient.createAoi(
        activeIncident.id,
        `Operator AOI ${new Date().toLocaleTimeString()}`,
        geometry
      );
      setAoiNotice(`Saved AOI (${created.area_km2} km²)`);
      await loadAois();
    } catch (err) {
      setAoiNotice(
        err instanceof Error ? err.message : 'Unable to save AOI (DB offline or auth required).'
      );
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-[var(--bg-canvas)]">
      <ModuleHeader
        title="Disaster Mapping"
        description="Full-canvas tactical map for AOI drawing, layer inspection, and Sentinel-1 flood analysis"
        icon={<Satellite className="h-4 w-4" />}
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
            <div className="flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              <select
                aria-label="India Quick Region"
                onChange={(e) => {
                  const reg = INDIA_REGIONS.find((r) => r.label === e.target.value);
                  if (reg) {
                    setFlyTarget({ center: reg.center, zoom: reg.zoom, key: Date.now() });
                  }
                }}
                className="r360-input rounded-md px-2 py-1 text-[11px]"
              >
                {INDIA_REGIONS.map((r) => (
                  <option key={r.label} value={r.label}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={() => setSatDrawerOpen((v) => !v)}
              aria-expanded={satDrawerOpen}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
                satDrawerOpen
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]'
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              <span>AOIs &amp; Imagery ({aois.length}/{scenes.length})</span>
            </button>
            <button
              type="button"
              disabled={!activeIncident || satLoading}
              onClick={() => void handleRunFloodCheck()}
              className="flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Run Flood Pipeline
            </button>
            <button
              type="button"
              disabled={!activeIncident || satLoading}
              onClick={() => void handleDiscoverScenes()}
              className="r360-btn-primary flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[11px] font-medium disabled:opacity-50"
            >
              <Search className="h-3.5 w-3.5" />
              {satLoading ? 'Querying CDSE...' : 'Discover Sentinel-1'}
            </button>
          </>
        }
      />

      {/* Full-Bleed Map Viewport */}
      <div className="relative flex-1 overflow-hidden">
        <Relief360Map
          heightClass="h-full"
          showLayerDrawerByDefault={false}
          allowAoiDraw
          allowCompare
          onAoiDrawn={handleAoiDrawn}
          flyToTarget={flyTarget}
        />

        {/* Floating Satellite & AOI Overlay Drawer (only opens when user expands) */}
        {satDrawerOpen && (
          <aside
            aria-label="AOI and Satellite Imagery Panel"
            className="r360-panel absolute inset-y-3 left-3 z-20 flex w-[calc(100%-1.5rem)] max-w-sm flex-col overflow-hidden rounded-xl shadow-2xl text-xs"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3.5 py-2.5">
              <div>
                <h2 className="font-semibold text-[var(--text-primary)]">AOIs &amp; Sentinel-1 SAR</h2>
                <p className="text-[10px] text-[var(--text-muted)]">
                  Manage drawn zones and Copernicus CDSE passes
                </p>
              </div>
              <button
                type="button"
                aria-label="Close imagery panel"
                onClick={() => setSatDrawerOpen(false)}
                className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-3.5">
              {(aoiNotice || satNotice || satLoading) && (
                <div className="space-y-1.5">
                  {satLoading && (
                    <BrandLoadingScreen
                      variant="inline"
                      label="Querying Copernicus Sentinel-1 pipeline..."
                    />
                  )}
                  {aoiNotice && (
                    <div className="r360-badge-info rounded-md px-2.5 py-1.5 text-[11px]">
                      {aoiNotice}
                    </div>
                  )}
                  {satNotice && (
                    <div className="r360-badge-warning rounded-md px-2.5 py-1.5 text-[11px] leading-snug">
                      {satNotice}
                    </div>
                  )}
                </div>
              )}

              {/* Search Window */}
              <div className="space-y-2">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Acquisition Window
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="pre-date" className="mb-1 flex items-center gap-1 text-[10px] text-[var(--text-muted)]">
                      <Calendar className="h-3 w-3" /> Pre-Event
                    </label>
                    <input
                      id="pre-date"
                      type="date"
                      value={preDate}
                      onChange={(e) => setPreDate(e.target.value)}
                      className="r360-input w-full rounded px-2 py-1 text-[11px]"
                    />
                  </div>
                  <div>
                    <label htmlFor="post-date" className="mb-1 flex items-center gap-1 text-[10px] text-[var(--text-muted)]">
                      <Calendar className="h-3 w-3" /> Post-Event
                    </label>
                    <input
                      id="post-date"
                      type="date"
                      value={postDate}
                      onChange={(e) => setPostDate(e.target.value)}
                      className="r360-input w-full rounded px-2 py-1 text-[11px]"
                    />
                  </div>
                </div>
                {satStatus && (
                  <div className="r360-surface flex items-center justify-between rounded-md px-2.5 py-1.5 text-[11px]">
                    <span className="text-[var(--text-muted)]">CDSE Discovery</span>
                    <span className="font-mono-data font-medium text-[var(--text-primary)]">
                      {satStatus.discovery_available ? 'Ready' : 'Unavailable'} · Auth:{' '}
                      {satStatus.download_authorized ? 'Configured' : 'Public'}
                    </span>
                  </div>
                )}
              </div>

              {/* Saved AOIs */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  <span>Areas of Interest ({aois.length})</span>
                  {floodProgression.length > 0 && (
                    <span>{floodProgression.length} steps</span>
                  )}
                </div>
                {aois.length === 0 ? (
                  <div className="r360-surface flex items-center gap-2 rounded-md p-2.5 text-[11px] text-[var(--text-muted)]">
                    <PlusCircle className="h-3.5 w-3.5 shrink-0" />
                    <span>Draw a box or polygon directly on the map canvas.</span>
                  </div>
                ) : (
                  <div className="space-y-1">
                    {aois.map((a) => (
                      <div
                        key={a.id}
                        className="r360-surface flex items-center justify-between rounded-md px-2.5 py-1.5"
                      >
                        <span className="truncate text-[var(--text-secondary)]">{a.name}</span>
                        <span className="ml-2 shrink-0 font-mono-data text-[10px] text-[var(--accent-text)]">
                          {a.area_km2} km²
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Saved Satellite Passes */}
              <div className="space-y-1.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Sentinel-1 Passes ({scenes.length})
                </div>
                {scenes.length === 0 ? (
                  <div className="r360-surface rounded-md p-2.5 text-[11px] text-[var(--text-muted)]">
                    No passes stored yet. Click <strong>Discover Sentinel-1</strong>.
                  </div>
                ) : (
                  <div className="space-y-1.5">
                    {scenes.slice(0, 8).map((sc) => (
                      <div
                        key={sc.id}
                        className="r360-surface flex items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-[10px]"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-mono-data font-medium text-[var(--text-primary)]">
                            {sc.scene_id}
                          </div>
                          <div className="text-[var(--text-muted)]">
                            {sc.sensor} {sc.polarization || ''} ·{' '}
                            {sc.acquisition_time
                              ? new Date(sc.acquisition_time).toLocaleDateString()
                              : 'Timestamp N/A'}{' '}
                            · {sc.download_status}
                          </div>
                        </div>
                        {activeIncident && (
                          <button
                            type="button"
                            title="Check / Download SAR product"
                            onClick={async () => {
                              try {
                                const dl = await apiClient.downloadScene(activeIncident.id, sc.id);
                                setSatNotice(
                                  String(dl.message || dl.status || 'Download status updated.')
                                );
                                await loadSatelliteData();
                              } catch (err) {
                                setSatNotice(
                                  err instanceof Error ? err.message : 'Download request failed.'
                                );
                              }
                            }}
                            className="shrink-0 rounded border border-[var(--border-subtle)] p-1 text-[var(--accent-text)] hover:bg-[var(--bg-hover)]"
                          >
                            <Download className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </aside>
        )}

        {/* Feature Inspector Drawer */}
        {(selectedFeature || featureLoading) && (
          <div className="absolute inset-y-3 right-3 z-20 w-[calc(100%-1.5rem)] max-w-xs overflow-hidden rounded-xl shadow-2xl">
            <FeatureDetailPanel
              feature={selectedFeature}
              loading={featureLoading}
              onClose={clearFeature}
            />
          </div>
        )}

        {/* Bottom Floating Timeline Trigger / Overlay */}
        <div className="absolute bottom-3 left-3 z-20">
          {!timelineOpen ? (
            <button
              type="button"
              onClick={() => setTimelineOpen(true)}
              className="r360-panel inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] shadow-lg hover:border-[var(--accent-primary)] hover:text-[var(--text-primary)]"
            >
              <Clock className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              <span>Imagery &amp; Operations Timeline</span>
            </button>
          ) : (
            <div className="r360-panel w-[calc(100vw-2rem)] max-w-3xl overflow-hidden rounded-xl shadow-2xl">
              <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3 py-1.5 text-[11px]">
                <span className="font-semibold text-[var(--text-primary)]">Timeline</span>
                <button
                  type="button"
                  onClick={() => setTimelineOpen(false)}
                  className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                >
                  Close
                </button>
              </div>
              <TimelineStrip incidentId={activeIncident?.id} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
