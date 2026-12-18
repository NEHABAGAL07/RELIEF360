import React, { useCallback, useEffect, useState } from 'react';
import { Play, ShieldAlert } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import { CollapsibleSection, ModuleHeader } from '../components/ui';
import type { VulnerabilityZone } from '../types/relief360';

export const PreparednessPage: React.FC = () => {
  const { activeIncident } = useIncident();
  const [zones, setZones] = useState<VulnerabilityZone[]>([]);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const incidentId = activeIncident?.id;
  const loadZones = useCallback(async () => {
    setLoading(true);
    try {
      const list = (await apiClient.listVulnerability(
        incidentId
      )) as unknown as VulnerabilityZone[];
      setZones(list || []);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to load vulnerability records.');
    } finally {
      setLoading(false);
    }
  }, [incidentId]);

  useEffect(() => {
    void loadZones();
  }, [loadZones]);

  const handleCompute = async () => {
    if (!activeIncident) return;
    setLoading(true);
    setNotice(null);
    try {
      const res = await apiClient.computeVulnerability(activeIncident.id);
      await loadZones();
      const status = res.status ? String(res.status) : 'completed';
      const msg = res.reason || res.message || res.notice || res.error;
      setNotice(msg ? String(msg) : `Vulnerability analysis status: ${status}`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'DEM computation unavailable.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <ModuleHeader
        title="Pre-Disaster Susceptibility & Preparedness"
        description="Assess terrain slope and low-lying elevation risk prior to flood events"
        icon={<ShieldAlert className="h-4 w-4" />}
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
          <button
            type="button"
            disabled={!activeIncident || loading}
            onClick={() => void handleCompute()}
            className="r360-btn-primary inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {loading ? 'Running DEM Check...' : 'Compute DEM Susceptibility'}
          </button>
        }
      />

      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8 text-xs">
        <div className="mx-auto max-w-6xl space-y-5">
        <CollapsibleSection
          title="Methodology Boundary"
          subtitle="Pre-disaster terrain susceptibility vs. live flood extent"
          defaultOpen={zones.length === 0}
        >
          <p className="text-[11px] leading-relaxed text-[var(--text-secondary)]">
            Terrain susceptibility zones reflect pre-disaster DEM slope &amp; low-lying elevation risk only. They are never presented as real-time flood extent. When no local GeoTIFF DEM raster is configured, the service reports unavailable status honestly.
          </p>
        </CollapsibleSection>

        {notice && (
          <div className="r360-badge-info rounded-lg px-3 py-2 text-[var(--text-primary)]">
            {notice}
          </div>
        )}

        {loading && zones.length === 0 ? (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="r360-skeleton h-28 rounded-lg" />
            ))}
          </div>
        ) : zones.length === 0 ? (
          <EmptyOrUnavailableState
            title="No Susceptibility Zones Computed Yet"
            description="Run Compute DEM Susceptibility when an elevation GeoTIFF (SRTM / Copernicus DEM) is configured on the server, or inspect an incident with pre-loaded susceptibility records."
          />
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
            {zones.map((z) => (
              <div key={z.id} className="r360-panel rounded-lg p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--text-primary)]">
                    {z.region_name || `Zone ${z.id.slice(0, 8)}`}
                  </span>
                  <ProvenanceBadge isDemo={z.is_demo} dataRole={z.data_role || undefined} />
                </div>
                <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                  <div className="r360-surface rounded-md px-2 py-1">
                    <div className="text-[10px] text-[var(--text-muted)]">Susceptibility</div>
                    <div className="font-semibold uppercase text-[var(--accent-text)]">
                      {z.susceptibility_level || 'Not scored'}
                    </div>
                  </div>
                  <div className="r360-surface rounded-md px-2 py-1">
                    <div className="text-[10px] text-[var(--text-muted)]">Elevation / Slope</div>
                    <div className="font-mono-data text-[var(--text-primary)]">
                      {z.mean_elevation_m !== null && z.mean_elevation_m !== undefined
                        ? `${z.mean_elevation_m}m`
                        : 'N/A'}
                      {z.mean_slope_deg !== null && z.mean_slope_deg !== undefined
                        ? ` · ${z.mean_slope_deg}°`
                        : ''}
                    </div>
                  </div>
                </div>
                {z.methodology && (
                  <div className="text-[10px] text-[var(--text-muted)]">{z.methodology}</div>
                )}
              </div>
            ))}
          </div>
        )}
        </div>
      </div>
    </div>
  );
};
