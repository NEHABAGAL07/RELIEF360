import React from 'react';
import {
  Check,
  Compass,
  Globe,
  Layers,
  LocateFixed,
  MapPin,
  Mountain,
  PenTool,
  RefreshCw,
  Search,
  SplitSquareHorizontal,
  Square,
  X,
} from 'lucide-react';
import type {
  BasemapOption,
  CommandCenterMapLayersResponse,
  Incident,
  MapConfig,
  NationalIncidentMarkerDetail,
  PlaceSearchResult,
} from '../../types/relief360';
import { COMMAND_CENTER_LAYERS, LayerPanel, MAP_LAYERS } from '../LayerPanel';
import { SeverityBadge } from '../StatusBadges';

interface MapToolbarProps {
  commandCenterMode: boolean;
  layerDrawerOpen: boolean;
  setLayerDrawerOpen: React.Dispatch<React.SetStateAction<boolean>>;
  basemapId: string;
  setBasemapId: React.Dispatch<React.SetStateAction<string>>;
  mapConfig: MapConfig | null;
  activeBasemap: BasemapOption;
  isGlobe: boolean;
  setIsGlobe: React.Dispatch<React.SetStateAction<boolean>>;
  terrainEnabled: boolean;
  setTerrainEnabled: React.Dispatch<React.SetStateAction<boolean>>;
  handleFlyIndia: () => void;
  activeIncident: Incident | null;
  handleFlyIncident: () => void;
  legendOpen: boolean;
  setLegendOpen: React.Dispatch<React.SetStateAction<boolean>>;
  onRefreshMap?: () => void;
  mapLoading: boolean;
  searchInput: string;
  setSearchInput: React.Dispatch<React.SetStateAction<string>>;
  searchOpen: boolean;
  setSearchOpen: React.Dispatch<React.SetStateAction<boolean>>;
  placeResults: PlaceSearchResult[];
  setPlaceResults: React.Dispatch<React.SetStateAction<PlaceSearchResult[]>>;
  searchingPlaces: boolean;
  searchNotice: string | null;
  matchingIncidents: NationalIncidentMarkerDetail[];
  handlePlaceSearch: (e: React.FormEvent) => void;
  onSelectSearchIncident: (inc: NationalIncidentMarkerDetail) => void;
  onSelectSearchPlace: (p: PlaceSearchResult) => void;
  allowAoiDraw: boolean;
  drawMode: 'none' | 'polygon' | 'rectangle';
  setDrawMode: React.Dispatch<React.SetStateAction<'none' | 'polygon' | 'rectangle'>>;
  draftPoints: [number, number][];
  setDraftPoints: React.Dispatch<React.SetStateAction<[number, number][]>>;
  handleFinishPolygon: () => void;
  allowCompare: boolean;
  compareMode: boolean;
  setCompareMode: React.Dispatch<React.SetStateAction<boolean>>;
  tileWarning: string | null;
  mapError: string | null;
  visibleLayers: Record<string, boolean>;
  setVisibleLayers: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  layerCounts: Record<string, number>;
  layerStatus: Record<string, string>;
  floodOpacity: number;
  setFloodOpacity: React.Dispatch<React.SetStateAction<number>>;
  nationalMapData: CommandCenterMapLayersResponse | null;
}

export const MapToolbar: React.FC<MapToolbarProps> = ({
  commandCenterMode,
  layerDrawerOpen,
  setLayerDrawerOpen,
  basemapId,
  setBasemapId,
  mapConfig,
  activeBasemap,
  isGlobe,
  setIsGlobe,
  terrainEnabled,
  setTerrainEnabled,
  handleFlyIndia,
  activeIncident,
  handleFlyIncident,
  legendOpen,
  setLegendOpen,
  onRefreshMap,
  mapLoading,
  searchInput,
  setSearchInput,
  searchOpen,
  setSearchOpen,
  placeResults,
  setPlaceResults,
  searchingPlaces,
  searchNotice,
  matchingIncidents,
  handlePlaceSearch,
  onSelectSearchIncident,
  onSelectSearchPlace,
  allowAoiDraw,
  drawMode,
  setDrawMode,
  draftPoints,
  setDraftPoints,
  handleFinishPolygon,
  allowCompare,
  compareMode,
  setCompareMode,
  tileWarning,
  mapError,
  visibleLayers,
  setVisibleLayers,
  layerCounts,
  layerStatus,
  floodOpacity,
  setFloodOpacity,
  nationalMapData,
}) => {
  return (
    <div className="pointer-events-none absolute top-2.5 left-2.5 right-12 z-20 flex flex-col items-start gap-2 sm:top-3 sm:left-3 sm:right-14">
      <div className="maptools flex w-full flex-wrap items-center gap-1.5 [&>*]:pointer-events-auto">
        <button
          type="button"
          onClick={() => setLayerDrawerOpen((v) => !v)}
          className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
            layerDrawerOpen
              ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
              : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-primary)] hover:border-[var(--border-strong)]'
          }`}
        >
          <Layers className="h-3.5 w-3.5 text-[var(--accent-text)]" />
          Layers
        </button>

        <select
          aria-label="Basemap provider"
          value={basemapId}
          onChange={(e) => setBasemapId(e.target.value)}
          className="r360-input max-w-[130px] truncate rounded-md px-2 py-1.5 text-xs shadow-sm backdrop-blur-md min-[375px]:max-w-[165px] sm:max-w-[215px]"
        >
          {(mapConfig?.basemaps || [activeBasemap]).map((b) => (
            <option key={b.id} value={b.id}>
              {b.label}
            </option>
          ))}
        </select>

        <button
          type="button"
          onClick={() => setIsGlobe((g) => !g)}
          aria-pressed={isGlobe}
          title="Toggle 2D / Globe projection"
          className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
            isGlobe
              ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
              : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
          }`}
        >
          <Globe className="h-3.5 w-3.5" />
          {isGlobe ? 'Globe' : '2D'}
        </button>

        <button
          type="button"
          onClick={() => setTerrainEnabled((t) => !t)}
          aria-pressed={terrainEnabled}
          title={mapConfig?.terrain.notice || 'Terrain elevation'}
          className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
            terrainEnabled
              ? 'r360-badge-warning'
              : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
          }`}
        >
          <Mountain className="h-3.5 w-3.5" />
          Terrain
        </button>

        <button
          type="button"
          onClick={handleFlyIndia}
          className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 px-2 py-1.5 text-xs font-medium text-[var(--text-secondary)] shadow-sm backdrop-blur-md transition-colors hover:text-[var(--text-primary)]"
        >
          <Compass className="h-3.5 w-3.5 text-[var(--accent-text)]" />
          India
        </button>

        {activeIncident && (
          <button
            type="button"
            onClick={handleFlyIncident}
            className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 px-2 py-1.5 text-xs font-medium text-[var(--text-primary)] shadow-sm backdrop-blur-md transition-colors hover:border-[var(--accent-primary)]"
          >
            <LocateFixed className="h-3.5 w-3.5 text-[var(--accent-text)]" />
            Zoom Incident
          </button>
        )}

        {commandCenterMode && (
          <>
            <button
              type="button"
              onClick={() => setLegendOpen((v) => !v)}
              aria-pressed={legendOpen}
              className={`rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
                legendOpen
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              }`}
            >
              Legend
            </button>

            {onRefreshMap && (
              <button
                type="button"
                onClick={onRefreshMap}
                title="Refresh national map layers"
                aria-label="Refresh map"
                className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 px-2 py-1.5 text-xs font-medium text-[var(--text-primary)] shadow-sm backdrop-blur-md transition-colors hover:border-[var(--accent-primary)]"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 text-[var(--accent-text)] ${
                    mapLoading ? 'animate-spin' : ''
                  }`}
                />
                Refresh
              </button>
            )}

            <div className="relative w-full sm:w-auto">
              <form onSubmit={handlePlaceSearch} className="flex w-full items-center shadow-sm sm:w-auto">
                <div className="relative min-w-0 flex-1 sm:flex-none">
                  <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => {
                      setSearchInput(e.target.value);
                      if (e.target.value.trim().length >= 2) setSearchOpen(true);
                    }}
                    placeholder="Search city, state, country..."
                    aria-label="Search state, district, or location"
                    className="r360-input w-full min-w-0 rounded-l-md py-1.5 pl-7 pr-6 text-xs sm:w-48 md:w-56"
                  />
                  {searchInput && (
                    <button
                      type="button"
                      onClick={() => {
                        setSearchInput('');
                        setPlaceResults([]);
                        setSearchOpen(false);
                      }}
                      aria-label="Clear map search"
                      className="absolute right-1.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
                <button
                  type="submit"
                  className="r360-btn-primary rounded-r-md border border-l-0 border-[var(--accent-fill)] px-2.5 py-1.5 text-xs font-medium"
                >
                  Go
                </button>
              </form>

              {searchOpen &&
                (matchingIncidents.length > 0 ||
                  placeResults.length > 0 ||
                  searchingPlaces ||
                  searchNotice) && (
                  <div className="r360-panel absolute left-0 top-9 z-30 max-h-60 w-full max-w-[calc(100vw-2rem)] overflow-y-auto rounded-lg p-1.5 text-xs backdrop-blur-md sm:w-72">
                    {matchingIncidents.length > 0 && (
                      <div className="mb-1 border-b border-[var(--border-subtle)] pb-1">
                        <div className="px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-text)]">
                          Matching Incidents
                        </div>
                        {matchingIncidents.map((inc) => (
                          <button
                            key={inc.id}
                            type="button"
                            onClick={() => onSelectSearchIncident(inc)}
                            className="flex w-full items-center justify-between rounded-md px-2 py-1 text-left hover:bg-[var(--bg-hover)]"
                          >
                            <span className="truncate text-[var(--text-primary)]">{inc.name}</span>
                            <SeverityBadge severity={inc.severity} />
                          </button>
                        ))}
                      </div>
                    )}

                    {searchingPlaces && (
                      <div className="px-2 py-1 text-[11px] text-[var(--text-muted)]">
                        Querying geocoder...
                      </div>
                    )}
                    {searchNotice && !searchingPlaces && (
                      <div className="px-2 py-1 text-[11px] text-[var(--status-warning-text)]">
                        {searchNotice}
                      </div>
                    )}
                    {placeResults.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => onSelectSearchPlace(p)}
                        className="flex w-full items-start gap-1.5 rounded-md px-2 py-1 text-left hover:bg-[var(--bg-hover)]"
                      >
                        <MapPin className="mt-0.5 h-3 w-3 shrink-0 text-[var(--accent-text)]" />
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="truncate font-medium text-[var(--text-primary)]">
                              {p.name}
                            </span>
                            <span className="shrink-0 rounded bg-[var(--bg-muted)] px-1 text-[9px] uppercase text-[var(--text-muted)]">
                              {p.feature_type}
                            </span>
                          </div>
                          <div className="truncate text-[10px] text-[var(--text-muted)]">
                            {[p.subdistrict, p.district, p.state, p.country]
                              .filter(Boolean)
                              .join(' · ') || p.display_name}
                          </div>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
            </div>
          </>
        )}

        {allowAoiDraw && (
          <>
            <button
              type="button"
              onClick={() => {
                setDraftPoints([]);
                setDrawMode(drawMode === 'rectangle' ? 'none' : 'rectangle');
              }}
              className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
                drawMode === 'rectangle'
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-primary)] hover:border-[var(--border-strong)]'
              }`}
            >
              <Square className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Draw Box AOI
            </button>
            <button
              type="button"
              onClick={() => {
                setDraftPoints([]);
                setDrawMode(drawMode === 'polygon' ? 'none' : 'polygon');
              }}
              className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
                drawMode === 'polygon'
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-primary)] hover:border-[var(--border-strong)]'
              }`}
            >
              <PenTool className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Draw Polygon AOI
            </button>
          </>
        )}

        {allowCompare && (
          <button
            type="button"
            onClick={() => setCompareMode((c) => !c)}
            aria-pressed={compareMode}
            className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
              compareMode
                ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-primary)] hover:border-[var(--border-strong)]'
            }`}
          >
            <SplitSquareHorizontal className="h-3.5 w-3.5 text-[var(--accent-text)]" />
            Before/After
          </button>
        )}
      </div>

      {/* AOI Drawing Instructions Bar */}
      {drawMode !== 'none' && (
        <div className="r360-panel pointer-events-auto flex flex-wrap items-center gap-2 rounded-lg px-3 py-1.5 text-xs text-[var(--text-primary)]">
          <span>
            {drawMode === 'rectangle'
              ? draftPoints.length === 0
                ? 'Click first corner of AOI box on map'
                : 'Click opposite corner to finish AOI box'
              : `Click polygon vertices (${draftPoints.length} placed)`}
          </span>
          {drawMode === 'polygon' && draftPoints.length >= 3 && (
            <button
              type="button"
              onClick={handleFinishPolygon}
              className="r360-btn-primary flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium"
            >
              <Check className="h-3 w-3" /> Save AOI
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              setDraftPoints([]);
              setDrawMode('none');
            }}
            className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]"
          >
            <X className="h-3 w-3" /> Cancel
          </button>
        </div>
      )}

      {tileWarning && !mapError && (
        <div className="r360-badge-warning pointer-events-auto max-w-sm rounded px-2.5 py-1.5 text-[11px] shadow-lg backdrop-blur-md">
          {tileWarning}
        </div>
      )}

      {/* Layer Drawer */}
      {layerDrawerOpen && (
        <div className="layerbox r360-drawer-enter pointer-events-auto max-h-[45vh] w-[calc(100vw-2rem)] max-w-64 overflow-y-auto rounded-lg shadow-xl sm:max-h-[65vh] sm:w-64">
          <LayerPanel
            layers={commandCenterMode ? COMMAND_CENTER_LAYERS : MAP_LAYERS}
            visibleLayers={visibleLayers}
            layerCounts={layerCounts}
            layerStatus={layerStatus}
            floodOpacity={floodOpacity}
            onToggleLayer={(id) =>
              setVisibleLayers((prev) => ({ ...prev, [id]: !prev[id] }))
            }
            onFloodOpacityChange={setFloodOpacity}
          />
          {commandCenterMode && nationalMapData && (
            <div className="r360-panel mt-1.5 rounded-lg px-2.5 py-1.5 text-[10px] text-[var(--text-muted)]">
              {nationalMapData.boundaries_notice}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
