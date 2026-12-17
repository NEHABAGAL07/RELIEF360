import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Download, RefreshCw, Server } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { DataTable, type ColumnDef } from '../components/DataTable';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';

interface ImpactAssetRow {
  id: string;
  asset_type: string;
  name: string;
  osm_id?: string | null;
  exposure_status: string;
  field_damage_status: string;
  operational_status: string;
  source_data: string;
  is_demo: boolean;
}

export const ImpactAssessmentPage: React.FC = () => {
  const { activeIncident, selectedFeature, featureLoading, inspectFeature, clearFeature } =
    useIncident();

  const [impactSummary, setImpactSummary] = useState<Record<string, any> | null>(null);
  const [assets, setAssets] = useState<ImpactAssetRow[]>([]);
  const [assetTypeFilter, setAssetTypeFilter] = useState('');
  const [exposureFilter, setExposureFilter] = useState('');
  const [loading, setLoading] = useState(false);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const loadImpact = useCallback(async () => {
    if (!activeIncident) return;
    setLoading(true);
    try {
      const [sum, ast] = await Promise.all([
        apiClient.getImpactSummary(activeIncident.id),
        apiClient.getImpactAssets(
          activeIncident.id,
          assetTypeFilter || undefined,
          exposureFilter || undefined
        ),
      ]);
      setImpactSummary(sum);
      setAssets(ast as ImpactAssetRow[]);
    } catch {
      setImpactSummary(null);
      setAssets([]);
    } finally {
      setLoading(false);
    }
  }, [activeIncident, assetTypeFilter, exposureFilter]);

  useEffect(() => {
    void loadImpact();
  }, [loadImpact]);

  const handleIngestOsm = async () => {
    if (!activeIncident) return;
    setActionNotice('Querying OpenStreetMap Overpass API...');
    try {
      const res = await apiClient.ingestOsm(activeIncident.id);
      if (res.status === 'unavailable') {
        setActionNotice(`OSM Unavailable: ${res.error}`);
      } else {
        setActionNotice(
          `OSM Ingested (${res.attribution}): +${res.roads_added} roads, +${res.assets_added} assets, +${res.settlements_added} settlements.`
        );
        await loadImpact();
      }
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : 'OSM ingestion failed.');
    }
  };

  const handleRecompute = async () => {
    if (!activeIncident) return;
    setActionNotice('Recomputing GIS exposure intersections...');
    try {
      const res = await apiClient.recomputeImpact(activeIncident.id);
      setActionNotice(
        res.status === 'completed'
          ? `Recomputed exposure: ${res.exposed_assets} assets, ${res.exposed_roads} roads (${res.exposed_road_km} km).`
          : String(res.message || res.status)
      );
      await loadImpact();
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : 'Exposure recomputation failed.');
    }
  };

  const columns: ColumnDef<ImpactAssetRow>[] = [
    {
      key: 'name',
      header: 'Asset',
      render: (r) => (
        <div>
          <div className="font-medium text-[var(--text-primary)]">{r.name}</div>
          <div className="text-[10px] text-[var(--text-muted)] uppercase">{r.asset_type}</div>
        </div>
      ),
    },
    {
      key: 'exposure',
      header: 'Satellite Exposure',
      render: (r) => (
        <span
          className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
            r.exposure_status === 'potentially_exposed'
              ? 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300'
              : r.exposure_status === 'unexposed'
              ? 'bg-[var(--bg-muted)] text-[var(--text-secondary)]'
              : 'bg-[var(--bg-muted)] text-[var(--text-muted)]'
          }`}
        >
          {r.exposure_status.replace(/_/g, ' ')}
        </span>
      ),
    },
    {
      key: 'damage',
      header: 'Field Confirmation',
      render: (r) => (
        <span
          className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
            r.field_damage_status === 'damaged' || r.field_damage_status === 'destroyed'
              ? 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300'
              : r.field_damage_status === 'intact'
              ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
              : 'bg-[var(--bg-muted)] text-[var(--text-muted)]'
          }`}
        >
          {r.field_damage_status}
        </span>
      ),
    },
  ];

  const pop = impactSummary?.population;
  const infra = impactSummary?.infrastructure;
  const roads = impactSummary?.roads;

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-4 py-2 text-xs">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-amber-600 dark:text-amber-400" />
          <h1 className="text-sm font-semibold text-[var(--text-primary)]">Impact Assessment</h1>
          {activeIncident && (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={handleIngestOsm}
            disabled={!activeIncident}
            className="flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
          >
            <Server className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
            Fetch OSM Infrastructure
          </button>
          <button
            type="button"
            onClick={handleRecompute}
            disabled={!activeIncident}
            className="flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5 text-sky-600 dark:text-cyan-400" />
            Recompute Exposure
          </button>
          {activeIncident && (
            <a
              href={apiClient.getImpactExportUrl(activeIncident.id)}
              className="flex items-center gap-1 rounded border border-sky-300 dark:border-cyan-500/40 bg-sky-50 dark:bg-cyan-500/15 px-2.5 py-1 text-[11px] text-sky-800 dark:text-cyan-200 hover:bg-sky-100 dark:hover:bg-cyan-500/25"
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </a>
          )}
        </div>
      </div>

      <div className="flex flex-1 flex-col md:flex-row overflow-hidden">
        {/* Left Analytical Panel */}
<<<<<<< HEAD
        <div className="w-full md:w-[480px] max-h-[50%] md:max-h-none shrink-0 overflow-y-auto border-b md:border-b-0 md:border-r border-[#1c2c5c] bg-[#050b1a] p-3 text-xs space-y-3">
=======
        <div className="w-full md:w-[480px] shrink-0 overflow-y-auto border-r border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs space-y-3">
>>>>>>> 86141b654dd012b17c616003a3b45046332198ff
          {actionNotice && (
            <div className="rounded border border-sky-300 dark:border-cyan-500/40 bg-sky-50 dark:bg-cyan-950/30 p-2 text-[11px] text-sky-900 dark:text-cyan-100">
              {actionNotice}
            </div>
          )}

          {!activeIncident ? (
            <EmptyOrUnavailableState
              title="No Incident Selected"
              description="Select or create an incident to inspect infrastructure exposure."
            />
          ) : (
            <>
              <div className="rounded border border-amber-300 dark:border-amber-500/30 bg-amber-50/70 dark:bg-amber-950/20 p-2 text-[11px] text-amber-800 dark:text-amber-200">
                <strong>Exposure vs. Confirmed Damage:</strong> Satellite intersection identifies{' '}
                <em>potentially exposed</em> assets only. Structural damage requires field confirmation.
              </div>

              {/* Compact Metrics */}
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                  <div className="text-[10px] uppercase text-[var(--text-muted)]">Buildings Exposed</div>
                  <div className="mt-0.5 font-mono-data text-sm font-semibold text-amber-700 dark:text-amber-300">
                    {infra?.buildings?.potentially_exposed ?? 'Not analyzed'} /{' '}
                    {infra?.buildings?.total ?? 0}
                  </div>
                </div>
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                  <div className="text-[10px] uppercase text-[var(--text-muted)]">Exposed Road Length</div>
                  <div className="mt-0.5 font-mono-data text-sm font-semibold text-blue-700 dark:text-blue-300">
                    {roads?.exposed_length_km !== null && roads?.exposed_length_km !== undefined
                      ? `${roads.exposed_length_km} km`
                      : 'Not analyzed'}
                  </div>
                </div>
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                  <div className="text-[10px] uppercase text-[var(--text-muted)]">Bridges (Exposed / Damaged)</div>
                  <div className="mt-0.5 font-mono-data text-sm font-semibold text-sky-700 dark:text-cyan-300">
                    {infra?.bridges?.potentially_exposed ?? 'N/A'} /{' '}
                    {infra?.bridges?.field_damaged_or_destroyed ?? 0}
                  </div>
                </div>
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                  <div className="text-[10px] uppercase text-[var(--text-muted)]">Population Exposure</div>
                  <div className="mt-0.5 font-mono-data text-sm font-semibold text-[var(--text-secondary)]">
                    {pop?.status === 'completed' && pop.total_exposed !== null
                      ? pop.total_exposed.toLocaleString()
                      : 'Unavailable'}
                  </div>
                  <div className="mt-0.5 text-[10px] text-[var(--text-muted)] truncate" title={pop?.methodology || ''}>
                    {pop?.methodology || 'Requires WorldPop/GPW raster'}
                  </div>
                </div>
              </div>

              {/* Filters */}
              <div className="flex items-center gap-2">
                <select
                  aria-label="Filter by asset type"
                  value={assetTypeFilter}
                  onChange={(e) => setAssetTypeFilter(e.target.value)}
                  className="flex-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-xs text-[var(--text-primary)]"
                >
                  <option value="">All Asset Types</option>
                  <option value="building">Buildings</option>
                  <option value="bridge">Bridges</option>
                  <option value="hospital">Hospitals</option>
                  <option value="shelter">Shelters</option>
                </select>
                <select
                  aria-label="Filter by exposure status"
                  value={exposureFilter}
                  onChange={(e) => setExposureFilter(e.target.value)}
                  className="flex-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-xs text-[var(--text-primary)]"
                >
                  <option value="">All Exposure States</option>
                  <option value="potentially_exposed">Potentially Exposed</option>
                  <option value="unexposed">Unexposed</option>
                  <option value="not_analyzed">Not Analyzed</option>
                </select>
              </div>

              {loading ? (
                <div className="text-[var(--text-muted)]">Loading infrastructure records...</div>
              ) : (
                <DataTable
                  columns={columns}
                  rows={assets}
                  rowKey={(r) => r.id}
                  emptyMessage="No infrastructure assets match the active filters."
                  onRowClick={(r) => void inspectFeature(r.asset_type, r.id)}
                />
              )}
            </>
          )}
        </div>

        {/* Map View */}
        <div className="flex-1 h-full min-h-[260px] relative overflow-hidden">
          <Relief360Map heightClass="h-full" />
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
    </div>
  );
};
