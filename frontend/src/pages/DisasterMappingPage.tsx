import React, { useCallback, useEffect, useState } from 'react';
import type { Geometry } from 'geojson';
import { Calendar, MapPin, PlusCircle, Satellite } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { ResqxMap } from '../components/ResqxMap';
import { ProvenanceBadge } from '../components/StatusBadges';
import { TimelineStrip } from '../components/TimelineStrip';
import type { AoiRecord } from '../types/resqx';

const INDIA_REGIONS: { label: string; center: [number, number]; zoom: number }[] = [
  { label: 'India Overview', center: [78.9629, 22.5937], zoom: 4.3 },
  { label: 'Assam (Brahmaputra)', center: [92.125, 26.205], zoom: 10.8 },
  { label: 'Bihar (Kosi Basin)', center: [86.85, 26.15], zoom: 9.5 },
  { label: 'Kerala (Wayanad)', center: [76.13, 11.68], zoom: 10.5 },
  { label: 'Mumbai MMR', center: [72.88, 19.08], zoom: 10.8 },
  { label: 'Uttarakhand (Chamoli)', center: [79.56, 30.40], zoom: 10.2 },
];

export const DisasterMappingPage: React.FC = () => {
  const { activeIncident, selectedFeature, featureLoading, clearFeature } = useIncident();
  const [aois, setAois] = useState<AoiRecord[]>([]);
  const [preDate, setPreDate] = useState('2024-06-20');
  const [postDate, setPostDate] = useState('2024-07-15');
  const [flyTarget, setFlyTarget] = useState<{
    center: [number, number];
    zoom: number;
    key: number;
  } | null>(null);
  const [aoiNotice, setAoiNotice] = useState<string | null>(null);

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

  useEffect(() => {
    void loadAois();
  }, [loadAois]);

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
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1d3250] bg-[#0b1526] px-3 py-2 text-xs">
        <div className="flex items-center gap-2">
          <Satellite className="h-4 w-4 text-cyan-400" />
          <h1 className="text-sm font-semibold text-white">Disaster Mapping</h1>
          {activeIncident && (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          )}
        </div>

        {/* Date Window & India-First Region Presets */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded border border-[#1d3250] bg-[#101e34] px-2 py-1">
            <Calendar className="h-3.5 w-3.5 text-slate-400" />
            <label htmlFor="pre-date" className="text-[10px] text-slate-400">
              Pre:
            </label>
            <input
              id="pre-date"
              type="date"
              value={preDate}
              onChange={(e) => setPreDate(e.target.value)}
              className="bg-transparent text-[11px] text-slate-100 focus:outline-none"
            />
            <label htmlFor="post-date" className="ml-1 text-[10px] text-slate-400">
              Post:
            </label>
            <input
              id="post-date"
              type="date"
              value={postDate}
              onChange={(e) => setPostDate(e.target.value)}
              className="bg-transparent text-[11px] text-slate-100 focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-1">
            <MapPin className="h-3.5 w-3.5 text-cyan-400" />
            <select
              aria-label="India Quick Region"
              onChange={(e) => {
                const reg = INDIA_REGIONS.find((r) => r.label === e.target.value);
                if (reg) {
                  setFlyTarget({ center: reg.center, zoom: reg.zoom, key: Date.now() });
                }
              }}
              className="rounded border border-[#1d3250] bg-[#101e34] px-2 py-1 text-[11px] text-slate-100"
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
      <div className="flex flex-1 overflow-hidden">
        <aside className="hidden lg:flex w-72 shrink-0 flex-col border-r border-[#1d3250] bg-[#091220] p-3 text-xs space-y-3 overflow-y-auto">
          <div className="rounded border border-[#1d3250] bg-[#101e34] p-2.5 space-y-1.5">
            <div className="flex items-center justify-between font-semibold text-slate-200">
              <span className="flex items-center gap-1.5">
                <PlusCircle className="h-3.5 w-3.5 text-cyan-400" />
                Areas of Interest (AOI)
              </span>
              <span className="font-mono text-[10px] text-slate-400">{aois.length}</span>
            </div>
            <p className="text-[11px] text-slate-400">
              Use <strong>Draw Box AOI</strong> or <strong>Draw Polygon AOI</strong> on the map to persist an AOI for scene discovery &amp; flood segmentation.
            </p>
            {aoiNotice && (
              <div className="rounded border border-cyan-500/40 bg-cyan-950/30 px-2 py-1 text-[11px] text-cyan-200">
                {aoiNotice}
              </div>
            )}
            <div className="space-y-1 pt-1">
              {aois.length === 0 ? (
                <div className="text-[11px] text-slate-500">No custom AOIs saved yet.</div>
              ) : (
                aois.map((a) => (
                  <div
                    key={a.id}
                    className="flex items-center justify-between rounded border border-[#1d3250] bg-[#0b1526] px-2 py-1.5"
                  >
                    <span className="truncate text-slate-200">{a.name}</span>
                    <span className="ml-2 shrink-0 font-mono text-[10px] text-cyan-300">
                      {a.area_km2} km²
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded border border-[#1d3250] bg-[#0b1526] p-2.5 space-y-1.5">
            <div className="font-semibold text-slate-200">Sentinel-1 / Sentinel-2 Pipeline</div>
            <div className="text-[11px] text-slate-400">
              Selected Window: <span className="font-mono text-slate-200">{preDate}</span> →{' '}
              <span className="font-mono text-slate-200">{postDate}</span>
            </div>
            <div className="text-[11px] text-amber-300/90">
              Live CDSE scene discovery &amp; AI flood inference run in Phase 8 (configure <code className="text-amber-200">CDSE_CLIENT_ID</code> / <code className="text-amber-200">CDSE_CLIENT_SECRET</code>).
            </div>
          </div>
        </aside>

        <div className="relative flex-1 overflow-hidden">
          <ResqxMap
            heightClass="h-full"
            showLayerDrawerByDefault
            allowAoiDraw
            allowCompare
            onAoiDrawn={handleAoiDrawn}
            flyToTarget={flyTarget}
          />
        </div>

        {(selectedFeature || featureLoading) && (
          <div className="w-80 shrink-0 h-full">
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
