import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Download,
  Map as MapIcon,
  RefreshCw,
  Server,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { DataTable, type ColumnDef } from '../components/DataTable';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { Relief360Map } from '../components/Relief360Map';
import { EmptyOrUnavailableState, ProvenanceBadge } from '../components/StatusBadges';
import { BrandLoadingScreen } from '../components/brand';
import { CollapsibleSection, ModuleHeader } from '../components/ui';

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
  const [mapDrawerOpen, setMapDrawerOpen] = useState(false);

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
      header: 'Asset & Classification',
      render: (r) => (
        <div>
          <div className="font-medium text-[var(--text-primary)]">{r.name}</div>
          <div className="text-[10px] uppercase text-[var(--text-muted)]">{r.asset_type}</div>
        </div>
      ),
    },
    {
      key: 'exposure',
      header: 'Satellite Intersection',
      render: (r) => (
        <span
          className={`rounded px-2 py-0.5 text-[10px] font-medium ${
            r.exposure_status === 'potentially_exposed'
              ? 'r360-badge-warning'
              : 'bg-[var(--bg-muted)] text-[var(--text-secondary)]'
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
          className={`rounded px-2 py-0.5 text-[10px] font-medium ${
            r.field_damage_status === 'damaged' || r.field_damage_status === 'destroyed'
              ? 'r360-badge-critical'
              : r.field_damage_status === 'intact'
              ? 'r360-badge-resolved'
              : 'bg-[var(--bg-muted)] text-[var(--text-muted)]'
          }`}
        >
          {r.field_damage_status}
        </span>
      ),
    },
    {
      key: 'operational',
      header: 'Operational Status',
      render: (r) => (
        <span className="font-mono-data text-[11px] text-[var(--text-secondary)]">
          {r.operational_status.replace(/_/g, ' ')}
        </span>
      ),
    },
  ];

  const pop = impactSummary?.population;
  const infra = impactSummary?.infrastructure;
  const roads = impactSummary?.roads;

  const buildingExposed = Number(infra?.buildings?.potentially_exposed || 0);
  const buildingTotal = Number(infra?.buildings?.total || 0);
  const buildingPct = buildingTotal > 0 ? Math.min(100, Math.round((buildingExposed / buildingTotal) * 100)) : 0;

  const bridgeExposed = Number(infra?.bridges?.potentially_exposed || 0);
  const bridgeDamaged = Number(infra?.bridges?.field_damaged_or_destroyed || 0);
  const bridgeTotal = Number(infra?.bridges?.total || 0);

  return (
    <div className="relative flex h-full w-full flex-col overflow-hidden bg-[var(--bg-canvas)]">
      <ModuleHeader
        title="Impact Assessment"
        description="Structured exposure totals, asset vulnerability breakdown, and spatial verification"
        icon={<AlertTriangle className="h-4 w-4" />}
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
            <button
              type="button"
              onClick={() => setMapDrawerOpen((v) => !v)}
              className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
                mapDrawerOpen
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]'
              }`}
            >
              <MapIcon className="h-3.5 w-3.5" />
              {mapDrawerOpen ? 'Hide Map Drawer' : 'Inspect on Map'}
            </button>
            <button
              type="button"
              onClick={handleIngestOsm}
              disabled={!activeIncident}
              className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
            >
              <Server className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Fetch OSM
            </button>
            {activeIncident && (
              <a
                href={apiClient.getImpactExportUrl(activeIncident.id)}
                className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)]"
              >
                <Download className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                Export CSV
              </a>
            )}
            <button
              type="button"
              onClick={handleRecompute}
              disabled={!activeIncident}
              className="r360-btn-primary flex items-center gap-1 rounded-md px-3 py-1.5 text-[11px] font-medium disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Recompute Exposure
            </button>
          </>
        }
      />

      {/* Spacious Document-First Assessment Workspace */}
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-6xl space-y-6 text-xs">
          {actionNotice && (
            <div className="r360-badge-info rounded-lg px-3.5 py-2.5 text-[11px]">
              {actionNotice}
            </div>
          )}

          {!activeIncident ? (
            <EmptyOrUnavailableState
              title="No Incident Selected"
              description="Select or create an incident from the top bar to evaluate infrastructure exposure."
            />
          ) : (
            <>
              {/* Top Visual Exposure Summary (Proportional Bars + Honest Population Readout) */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                <div className="r360-panel rounded-xl p-5 space-y-4 lg:col-span-2">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                      Infrastructure Exposure Summary
                    </h2>
                    <span className="font-mono-data text-[11px] text-[var(--text-muted)]">
                      Satellite intersection vs. baseline inventory
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                    <div className="space-y-1.5">
                      <div className="flex items-baseline justify-between">
                        <span className="text-[11px] text-[var(--text-muted)]">Buildings Exposed</span>
                        <span className="font-mono-data font-semibold text-[var(--status-warning-text)]">
                          {infra?.buildings?.potentially_exposed ?? 'N/A'} / {buildingTotal}
                        </span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-[var(--bg-muted)]">
                        <div
                          className="h-full rounded-full bg-[var(--accent-action)] transition-all duration-300"
                          style={{ width: `${buildingPct}%` }}
                        />
                      </div>
                      <div className="text-[10px] text-[var(--text-muted)]">
                        {buildingTotal > 0 ? `${buildingPct}% in flood extent` : 'Awaiting asset inventory'}
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <div className="flex items-baseline justify-between">
                        <span className="text-[11px] text-[var(--text-muted)]">Exposed Roads</span>
                        <span className="font-mono-data font-semibold text-[var(--accent-text)]">
                          {roads?.exposed_length_km !== null && roads?.exposed_length_km !== undefined
                            ? `${roads.exposed_length_km} km`
                            : 'Not analyzed'}
                        </span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-[var(--bg-muted)]">
                        <div
                          className="h-full rounded-full bg-[#24563B] dark:bg-[#6866FF] transition-all duration-300"
                          style={{ width: roads?.exposed_length_km ? '65%' : '0%' }}
                        />
                      </div>
                      <div className="text-[10px] text-[var(--text-muted)]">
                        Segment intersection length
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <div className="flex items-baseline justify-between">
                        <span className="text-[11px] text-[var(--text-muted)]">Bridges (Exp / Dmg)</span>
                        <span className="font-mono-data font-semibold text-[var(--status-info-text)]">
                          {infra?.bridges?.potentially_exposed ?? 'N/A'} / {bridgeDamaged}
                        </span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-[var(--bg-muted)]">
                        <div
                          className="h-full rounded-full bg-[#080909] dark:bg-[#B8B8FF] transition-all duration-300"
                          style={{
                            width:
                              bridgeTotal > 0
                                ? `${Math.min(100, Math.round((bridgeExposed / bridgeTotal) * 100))}%`
                                : '0%',
                          }}
                        />
                      </div>
                      <div className="text-[10px] text-[var(--text-muted)]">
                        {bridgeDamaged} field-confirmed damaged
                      </div>
                    </div>
                  </div>
                </div>

                {/* Population Exposure Callout */}
                <div className="r360-forest flex flex-col justify-between rounded-xl p-5 space-y-2 shadow-sm">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#FFFFFF]/75 dark:text-[#B8B8FF]">
                    Population Exposure
                  </div>
                  <div className="font-mono-data text-3xl font-semibold text-[#FFFFFF] dark:text-[#C9E8FF]">
                    {pop?.status === 'completed' && pop.total_exposed !== null
                      ? pop.total_exposed.toLocaleString()
                      : 'Unavailable'}
                  </div>
                  <p className="text-[11px] leading-relaxed text-[#F5F5F2]/85 dark:text-[#B0CFEA]">
                    {pop?.methodology || 'Requires permitted WorldPop or GPW GeoTIFF population raster.'}
                  </p>
                </div>
              </div>

              <CollapsibleSection
                title="Data Integrity &amp; Epistemic Note"
                subtitle="How satellite exposure differs from structural field confirmation"
                defaultOpen={false}
              >
                <p className="text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  Spatial intersection identifies <em>potentially exposed</em> assets only. Structural damage requires verified on-ground field confirmation; RELIEF360 never estimates population by multiplying building counts.
                </p>
              </CollapsibleSection>

              {/* Main Scannable Asset Inventory Table */}
              <section className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                      Assessed Infrastructure Assets ({assets.length})
                    </h2>
                    <p className="text-[11px] text-[var(--text-muted)]">
                      Click any asset row to open its geometry &amp; field record in the slide-over inspector
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <div className="flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-muted)] p-0.5 text-[11px]">
                      {(
                        [
                          ['', 'All'],
                          ['potentially_exposed', 'Potentially Exposed'],
                          ['unexposed', 'Unexposed'],
                        ] as const
                      ).map(([val, label]) => (
                        <button
                          key={label}
                          type="button"
                          onClick={() => setExposureFilter(val)}
                          className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                            exposureFilter === val
                              ? 'bg-[var(--bg-panel)] text-[var(--text-primary)] shadow-sm'
                              : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>

                    <select
                      aria-label="Filter by asset type"
                      value={assetTypeFilter}
                      onChange={(e) => setAssetTypeFilter(e.target.value)}
                      className="r360-input rounded-lg px-2.5 py-1.5 text-[11px]"
                    >
                      <option value="">All Asset Types</option>
                      <option value="building">Buildings</option>
                      <option value="bridge">Bridges</option>
                      <option value="hospital">Hospitals</option>
                      <option value="shelter">Shelters</option>
                    </select>
                  </div>
                </div>

                {loading ? (
                  <BrandLoadingScreen
                    variant="panel"
                    label="Evaluating infrastructure exposure"
                    sublabel="Cross-checking OSM corridors against mapped flood polygons"
                  />
                ) : (
                  <DataTable
                    columns={columns}
                    rows={assets}
                    rowKey={(r) => r.id}
                    emptyMessage="No infrastructure assets match the selected filters."
                    onRowClick={(r) => {
                      setMapDrawerOpen(true);
                      void inspectFeature(r.asset_type, r.id);
                    }}
                  />
                )}
              </section>
            </>
          )}
        </div>
      </div>

      {/* Contextual Map & Asset Inspector Slide-Over Drawer */}
      {(mapDrawerOpen || selectedFeature || featureLoading) && (
        <aside
          aria-label="Impact Map and Feature Inspector"
          className="r360-panel fixed inset-y-0 right-0 z-40 flex w-full max-w-2xl flex-col border-l shadow-2xl"
        >
          <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-4 py-3 text-xs">
            <span className="font-semibold text-[var(--text-primary)]">
              Spatial Verification &amp; Asset Inspector
            </span>
            <button
              type="button"
              onClick={() => {
                setMapDrawerOpen(false);
                clearFeature();
              }}
              className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="flex flex-1 flex-col overflow-hidden sm:flex-row">
            <div className="relative min-h-[260px] flex-1">
              <Relief360Map heightClass="h-full" />
            </div>
            {(selectedFeature || featureLoading) && (
              <div className="h-64 w-full shrink-0 border-t border-[var(--border-subtle)] sm:h-full sm:w-72 sm:border-l sm:border-t-0">
                <FeatureDetailPanel
                  feature={selectedFeature}
                  loading={featureLoading}
                  onClose={clearFeature}
                />
              </div>
            )}
          </div>
        </aside>
      )}
    </div>
  );
};
