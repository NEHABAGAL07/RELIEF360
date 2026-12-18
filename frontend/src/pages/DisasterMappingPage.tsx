import React, { useCallback, useEffect, useState } from 'react';
import type { Geometry } from 'geojson';
import { Calendar, Download, MapPin, Play, PlusCircle, Satellite, Search } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { ProvenanceBadge } from '../components/StatusBadges';
import { TimelineStrip } from '../components/TimelineStrip';
import type { AoiRecord, SatelliteScene } from '../types/relief360';

const INDIA_REGIONS: { label: string; center: [number, number]; zoom: number }[] = [
  { label: 'India Overview', center: [78.9629, 22.5937], zoom: 4.3 },
  { label: 'Assam (Brahmaputra)', center: [92.125, 26.205], zoom: 10.8 },
  { label: 'Bihar (Kosi Basin)', center: [86.85, 26.15], zoom: 9.5 },
  { label: 'Kerala (Wayanad)', center: [76.13, 11.68], zoom: 10.5 },
  { label: 'Mumbai MMR', center: [72.88, 19.08], zoom: 10.8 },
  { label: 'Uttarakhand (Chamoli)', center: [79.56, 30.40], zoom: 10.2 },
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
    try {
      const res = await apiClient.analyzeFlood(activeIncident.id, {
        mode: 'auto',
      });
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
      setAoiNotice(err instanceof Error ? err.message : 'Unable to save AOI (DB offline or auth required).');
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      {/* Top Workspace Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-3 py-2 text-xs">
        <div className="flex items-center gap-2">
          <Satellite className="h-4 w-4 text-sky-600 dark:text-cyan-400" />
          <h1 className="text-sm font-semibold text-[var(--text-primary)]">Disaster Mapping</h1>
          {activeIncident && (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          )}
        </div>

        {/* Date Window & India-First Region Presets */}
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          <div className="flex flex-wrap items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1">
            <Calendar className="h-3.5 w-3.5 text-[var(--text-muted)]" />
            <label htmlFor="pre-date" className="text-[10px] text-[var(--text-muted)]">
              Pre:
            </label>
            <input
              id="pre-date"
              type="date"
              value={preDate}
              onChange={(e) => setPreDate(e.target.value)}
              className="bg-transparent text-[11px] text-[var(--text-primary)] focus:outline-none"
            />
            <label htmlFor="post-date" className="ml-1 text-[10px] text-[var(--text-muted)]">
              Post:
            </label>
            <input
              id="post-date"
              type="date"
              value={postDate}
              onChange={(e) => setPostDate(e.target.value)}
              className="bg-transparent text-[11px] text-[var(--text-primary)] focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-1">
            <MapPin className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
            <select
              aria-label="India Quick Region"
              onChange={(e) => {
                const reg = INDIA_REGIONS.find((r) => r.label === e.target.value);
                if (reg) {
                  setFlyTarget({ center: reg.center, zoom: reg.zoom, key: Date.now() });
                }
              }}
              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] text-[var(--text-primary)]"
            >
              {INDIA_REGIONS.map((r) => (
                <option key={r.label} value={r.label}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Main Split: Left AOI/Imagery Panel + Center Map + Right Feature Detail */}
      <div className="relative flex flex-1 flex-col overflow-hidden lg:flex-row">
        <aside className="flex w-full max-h-[44%] shrink-0 flex-col border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs space-y-3 overflow-y-auto lg:max-h-none lg:w-72 xl:w-80 lg:border-b-0 lg:border-r">
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5">
            <div className="flex items-center justify-between font-semibold text-[var(--text-secondary)]">
              <span className="flex items-center gap-1.5">
                <PlusCircle className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
                Areas of Interest (AOI)
              </span>
              <span className="font-mono-data text-[10px] text-[var(--text-muted)]">{aois.length}</span>
            </div>
            <p className="text-[11px] text-[var(--text-muted)]">
              Use <strong>Draw Box AOI</strong> or <strong>Draw Polygon AOI</strong> on the map to persist an AOI for scene discovery &amp; flood segmentation.
            </p>
            {aoiNotice && (
              <div className="rounded border border-sky-300 dark:border-cyan-500/40 bg-sky-50 dark:bg-cyan-950/30 px-2 py-1 text-[11px] text-sky-800 dark:text-cyan-200">
                {aoiNotice}
              </div>
            )}
            <div className="space-y-1 pt-1">
              {aois.length === 0 ? (
                <div className="text-[11px] text-[var(--text-muted)]">No custom AOIs saved yet.</div>
              ) : (
                aois.map((a) => (
                  <div
                    key={a.id}
                    className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2 py-1.5"
                  >
                    <span className="truncate text-[var(--text-secondary)]">{a.name}</span>
                    <span className="ml-2 shrink-0 font-mono-data text-[10px] text-sky-700 dark:text-cyan-300">
                      {a.area_km2} km²
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="r360-panel rounded-lg p-3 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[var(--text-primary)]">
                Sentinel-1 SAR Pipeline
              </span>
              <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                {scenes.length} scenes
              </span>
            </div>

            <div className="text-[11px] text-[var(--text-muted)]">
              Window: <span className="font-mono-data text-[var(--text-secondary)]">{preDate}</span> →{' '}
              <span className="font-mono-data text-[var(--text-secondary)]">{postDate}</span>
            </div>

            {satStatus && (
              <div className="r360-surface rounded-md px-2 py-1.5 text-[11px]">
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-muted)]">CDSE Discovery</span>
                  <span className="font-mono-data font-medium text-[var(--text-primary)]">
                    {satStatus.discovery_available ? 'Public OData Ready' : 'Unavailable'}
                  </span>
                </div>
                <div className="mt-0.5 flex items-center justify-between">
                  <span className="text-[var(--text-muted)]">Download Auth</span>
                  <span className="font-mono-data font-medium text-[var(--text-primary)]">
                    {satStatus.download_authorized ? 'Configured' : 'Not Configured'}
                  </span>
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-1.5">
              <button
                type="button"
                disabled={!activeIncident || satLoading}
                onClick={() => void handleDiscoverScenes()}
                className="flex items-center justify-center gap-1.5 rounded-md bg-[var(--accent-primary)] px-2.5 py-1.5 text-[11px] font-medium text-white transition-opacity hover:opacity-90 disabled:opacity-50"
              >
                <Search className="h-3.5 w-3.5" />
                {satLoading ? 'Querying CDSE...' : 'Discover Sentinel-1'}
              </button>
              <button
                type="button"
                disabled={!activeIncident || satLoading}
                onClick={() => void handleRunFloodCheck()}
                className="flex items-center justify-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-primary)] transition-colors hover:border-[var(--accent-primary)] disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                Run Flood Analysis Pipeline
              </button>
            </div>

            {satNotice && (
              <div className="rounded-md border border-amber-300 bg-amber-50/80 px-2 py-1.5 text-[11px] leading-snug text-amber-900 dark:border-amber-500/35 dark:bg-amber-950/30 dark:text-amber-200">
                {satNotice}
              </div>
            )}

            {scenes.length > 0 && (
              <div className="space-y-1 pt-1">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Saved Satellite Passes
                </div>
                <div className="max-h-36 space-y-1 overflow-y-auto pr-0.5">
                  {scenes.slice(0, 6).map((sc) => (
                    <div
                      key={sc.id}
                      className="r360-surface flex items-center justify-between gap-2 rounded-md px-2 py-1 text-[10px]"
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
                          className="shrink-0 rounded border border-[var(--border-subtle)] p-1 text-[var(--accent-primary)] hover:bg-[var(--bg-hover)]"
                        >
                          <Download className="h-3 w-3" />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {floodProgression.length > 0 && (
              <div className="text-[10px] text-[var(--text-muted)]">
                Recorded flood progression steps:{' '}
                <span className="font-mono-data text-[var(--text-primary)]">
                  {floodProgression.length}
                </span>
              </div>
            )}
          </div>
        </aside>

        <div className="relative min-h-[240px] flex-1 overflow-hidden lg:h-full">
          <Relief360Map
            heightClass="h-full"
            showLayerDrawerByDefault
            allowAoiDraw
            allowCompare
            onAoiDrawn={handleAoiDrawn}
            flyToTarget={flyTarget}
          />
        </div>

        {(selectedFeature || featureLoading) && (
          <div className="absolute inset-y-0 right-0 z-30 h-full w-full shrink-0 sm:w-80 lg:static">
            <FeatureDetailPanel
              feature={selectedFeature}
              loading={featureLoading}
              onClose={clearFeature}
            />
          </div>
        )}
      </div>

      <TimelineStrip incidentId={activeIncident?.id} />
    </div>
  );
};
