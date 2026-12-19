import React, { useEffect, useRef, useState } from 'react';
import {
  ChevronDown,
  Compass,
  Crosshair,
  Globe,
  List,
  Moon,
  Mountain,
  PenTool,
  RefreshCw,
  Search,
  SplitSquareHorizontal,
  Square,
  X,
} from 'lucide-react';
import type {
  BasemapType,
  LayerVisibility,
  MapDisasterEvent,
} from '../../types/mapTypes';
import type {
  NationalIncidentMarkerDetail,
  PlaceSearchResult,
} from '../../types/relief360';
import { normalizeBasemapId } from '../../services/basemapConfig';
import { LayerControl } from './LayerControl';
import { SatelliteBasemapPopover } from './SatelliteBasemapPopover';

interface InteractiveMapChromeProps {
  layers: LayerVisibility;
  setLayers: React.Dispatch<React.SetStateAction<LayerVisibility>>;
  mapCenter: [number, number];
  activeIncident?: MapDisasterEvent | null;
  onJumpToTheater: (center: [number, number], zoom?: number) => void;
  onReturnToOverview?: () => void;
  isInspectMode?: boolean;
  onToggleInspectMode?: () => void;
  commandCenterMode?: boolean;
  mapLoading?: boolean;
  onRefreshMap?: () => void;
  searchInput?: string;
  setSearchInput?: (val: string) => void;
  onSearchSubmit?: (e: React.FormEvent) => void;
  searchOpen?: boolean;
  setSearchOpen?: (open: boolean) => void;
  placeResults?: PlaceSearchResult[];
  matchingIncidents?: NationalIncidentMarkerDetail[];
  searchingPlaces?: boolean;
  searchNotice?: string | null;
  onSelectSearchIncident?: (inc: NationalIncidentMarkerDetail) => void;
  onSelectSearchPlace?: (p: PlaceSearchResult) => void;
  allowAoiDraw?: boolean;
  drawMode?: 'none' | 'polygon' | 'rectangle';
  onSetDrawMode?: (mode: 'none' | 'polygon' | 'rectangle') => void;
  draftCount?: number;
  onFinishPolygon?: () => void;
  allowCompare?: boolean;
  compareMode?: boolean;
  onToggleCompare?: () => void;
}

export const InteractiveMapChrome: React.FC<InteractiveMapChromeProps> = ({
  layers,
  setLayers,
  mapCenter,
  activeIncident,
  onJumpToTheater,
  onReturnToOverview,
  isInspectMode = false,
  onToggleInspectMode,
  commandCenterMode = false,
  mapLoading = false,
  onRefreshMap,
  searchInput = '',
  setSearchInput,
  onSearchSubmit,
  searchOpen = false,
  setSearchOpen,
  placeResults = [],
  matchingIncidents = [],
  searchingPlaces = false,
  searchNotice = null,
  onSelectSearchIncident,
  onSelectSearchPlace,
  allowAoiDraw = false,
  drawMode = 'none',
  onSetDrawMode,
  draftCount = 0,
  onFinishPolygon,
  allowCompare = false,
  compareMode = false,
  onToggleCompare,
}) => {
  const [showBasemapMenu, setShowBasemapMenu] = useState(false);
  const [showTheaterMenu, setShowTheaterMenu] = useState(false);
  const [showLegend, setShowLegend] = useState(false);
  const basemapButtonRef = useRef<HTMLButtonElement>(null);
  const theaterContainerRef = useRef<HTMLDivElement>(null);
  const currentId = normalizeBasemapId(layers.basemap);

  useEffect(() => {
    if (!showTheaterMenu) return;
    const handleOutside = (e: MouseEvent) => {
      if (theaterContainerRef.current && !theaterContainerRef.current.contains(e.target as Node)) {
        setShowTheaterMenu(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, [showTheaterMenu]);

  const theaterPresets: {
    id: string;
    label: string;
    detail: string;
    coords: [number, number];
    zoom: number;
    highlight?: boolean;
  }[] = [
    {
      id: 'india',
      label: 'India Overview',
      detail: 'National operational view',
      coords: [22.5937, 78.9629],
      zoom: 5,
    },
    {
      id: 'silchar',
      label: '⚡ Silchar',
      detail: 'Cachar District, Assam',
      coords: [24.8333, 92.7789],
      zoom: 12,
      highlight: true,
    },
    {
      id: 'guwahati',
      label: 'Guwahati',
      detail: 'Kamrup Metro, Assam',
      coords: [26.1445, 91.7362],
      zoom: 12,
    },
    {
      id: 'chamoli',
      label: 'Chamoli',
      detail: 'Dhauliganga Gorge, Uttarakhand',
      coords: [30.495, 79.62],
      zoom: 12,
    },
  ];

  return (
    <>
      {/* TOP BAR OVERLAY: Single compact operational toolbar */}
      <div
        data-testid="map-top-toolbar"
        className="pointer-events-none absolute top-2.5 inset-x-2.5 z-[1000] flex items-center justify-between gap-1.5 select-none"
      >
        <div className="pointer-events-auto flex items-center gap-1.5 min-w-0">
          <LayerControl inline layers={layers} setLayers={setLayers} />

          {/* Map Display Mode Selector (Satellite / Terrain / Dark Mode) */}
          <div className="relative shrink-0">
            <button
              ref={basemapButtonRef}
              type="button"
              onClick={() => {
                setShowTheaterMenu(false);
                setShowBasemapMenu((v) => !v);
              }}
              aria-label="Basemap provider"
              aria-haspopup="dialog"
              aria-expanded={showBasemapMenu}
              title="Change Map Display Mode (Satellite, Terrain, Dark Mode)"
              className={`flex items-center space-x-1.5 h-8 px-2.5 rounded-lg bg-[#0e1629]/95 hover:bg-slate-900 border font-mono text-[11px] font-semibold shadow-xl transition-all cursor-pointer backdrop-blur-md whitespace-nowrap ${
                currentId === 'satellite'
                  ? 'border-cyan-500/60 text-cyan-200 hover:border-cyan-400'
                  : currentId === 'terrain'
                  ? 'border-emerald-500/60 text-emerald-200 hover:border-emerald-400'
                  : 'border-amber-500/60 text-amber-200 hover:border-amber-400'
              }`}
            >
              {currentId === 'satellite' && <Globe className="w-3.5 h-3.5 text-cyan-400 shrink-0" />}
              {currentId === 'terrain' && <Mountain className="w-3.5 h-3.5 text-emerald-400 shrink-0" />}
              {currentId === 'dark' && <Moon className="w-3.5 h-3.5 text-amber-300 shrink-0" />}
              <span>
                {currentId === 'satellite'
                  ? 'Satellite'
                  : currentId === 'terrain'
                  ? 'Terrain'
                  : 'Dark Mode'}
              </span>
              <ChevronDown
                className={`w-3.5 h-3.5 text-slate-400 transition-transform shrink-0 ${
                  showBasemapMenu ? 'rotate-180 text-cyan-400' : ''
                }`}
              />
            </button>

            <SatelliteBasemapPopover
              isOpen={showBasemapMenu}
              onClose={() => setShowBasemapMenu(false)}
              triggerRef={basemapButtonRef}
              activeBasemap={currentId}
              onSelectBasemap={(bm: BasemapType) =>
                setLayers((prev) => ({ ...prev, basemap: normalizeBasemapId(bm) }))
              }
            />
          </div>

          {/* Collapsible Theater Info & Quick-Jump Dropdown */}
          <div ref={theaterContainerRef} className="relative shrink-0">
            <button
              type="button"
              onClick={() => {
                setShowBasemapMenu(false);
                setShowTheaterMenu((v) => !v);
              }}
              aria-label="Theater quick jump"
              aria-haspopup="menu"
              aria-expanded={showTheaterMenu}
              title={`Active theater coordinates: ${mapCenter[0].toFixed(4)}° N, ${mapCenter[1].toFixed(4)}° E`}
              className={`flex items-center space-x-1.5 h-8 px-2.5 rounded-lg bg-[#0e1629]/95 hover:bg-slate-900 border font-mono text-[11px] font-semibold shadow-xl transition-all cursor-pointer backdrop-blur-md whitespace-nowrap ${
                showTheaterMenu
                  ? 'border-cyan-400 text-cyan-200'
                  : 'border-slate-700/80 text-slate-200 hover:border-cyan-500/60'
              }`}
            >
              <Compass className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
              <span className="hidden sm:inline">Theater</span>
              <ChevronDown
                className={`w-3 h-3 text-slate-400 transition-transform shrink-0 ${
                  showTheaterMenu ? 'rotate-180 text-cyan-400' : ''
                }`}
              />
            </button>

            {showTheaterMenu && (
              <div
                role="menu"
                aria-label="Theater destinations"
                className="absolute left-0 top-9 z-[1100] w-64 rounded-xl border border-cyan-500/40 bg-[#0a0f1d]/98 p-2.5 font-mono text-xs text-slate-200 shadow-2xl backdrop-blur-md"
              >
                <div className="mb-2 border-b border-slate-800 pb-2">
                  <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    <span className="h-2 w-2 rounded-full bg-red-500 animate-pulse" />
                    <span>THEATER</span>
                  </div>
                  <div className="mt-1 truncate text-[11px] font-bold uppercase text-cyan-300">
                    {activeIncident
                      ? `${activeIncident.state || 'INDIA'} • ${activeIncident.district || activeIncident.name}`
                      : 'NATIONAL • INDIA OVERVIEW'}
                  </div>
                  <div className="mt-0.5 text-[10px] text-slate-400">
                    [{mapCenter[0].toFixed(4)}° N, {mapCenter[1].toFixed(4)}° E]
                  </div>
                </div>

                <div className="space-y-1">
                  {theaterPresets.map((preset) => (
                    <button
                      key={preset.id}
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        onJumpToTheater(preset.coords, preset.zoom);
                        if (preset.id === 'india') onReturnToOverview?.();
                        setShowTheaterMenu(false);
                      }}
                      className={`flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-[11px] transition-colors cursor-pointer ${
                        preset.highlight
                          ? 'bg-cyan-950/70 hover:bg-cyan-900/80 border border-cyan-700/60 text-cyan-200 font-bold'
                          : 'bg-slate-900/70 hover:bg-slate-800 border border-slate-800 text-slate-200'
                      }`}
                    >
                      <span>{preset.label}</span>
                      <span className="text-[10px] font-normal text-slate-400 truncate ml-2">
                        {preset.detail}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          {onToggleInspectMode && (
            <button
              type="button"
              onClick={onToggleInspectMode}
              aria-pressed={isInspectMode}
              title="Toggle Click-to-Inspect Location Pin (or double-click anywhere on map)"
              className={`flex items-center space-x-1 h-8 px-2 rounded-lg border font-mono text-[11px] font-semibold shadow-xl transition-all cursor-pointer backdrop-blur-md shrink-0 whitespace-nowrap ${
                isInspectMode
                  ? 'bg-cyan-950/95 border-cyan-400 text-cyan-200'
                  : 'bg-[#0e1629]/95 border-slate-700/80 text-slate-300 hover:border-cyan-500/60 hover:text-white'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
              <span className="hidden 2xl:inline">Inspect</span>
            </button>
          )}
        </div>

        {/* Right Controls: Search, Refresh, AOI Draw, Before/After */}
        <div className="pointer-events-auto flex items-center gap-1.5 shrink-0">
          {commandCenterMode && setSearchInput && onSearchSubmit && (
            <div className="relative">
              <form onSubmit={onSearchSubmit} className="flex items-center shadow-xl">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => {
                      setSearchInput(e.target.value);
                      if (e.target.value.trim().length >= 2) setSearchOpen?.(true);
                    }}
                    placeholder="Search state, place..."
                    aria-label="Search state, district, or location"
                    className="h-8 w-32 sm:w-40 xl:w-44 rounded-l-lg border border-slate-700/80 bg-[#0e1629]/95 pl-7 pr-6 font-mono text-[11px] text-slate-100 placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                  />
                  {searchInput && (
                    <button
                      type="button"
                      onClick={() => {
                        setSearchInput('');
                        setSearchOpen?.(false);
                      }}
                      aria-label="Clear map search"
                      className="absolute right-1.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
                <button
                  type="submit"
                  className="h-8 rounded-r-lg border border-l-0 border-cyan-600/70 bg-cyan-950/90 px-2.5 font-mono text-[11px] font-bold text-cyan-200 hover:bg-cyan-900 cursor-pointer"
                >
                  Go
                </button>
              </form>

              {searchOpen &&
                (matchingIncidents.length > 0 ||
                  placeResults.length > 0 ||
                  searchingPlaces ||
                  searchNotice) && (
                  <div className="absolute right-0 top-9 z-[1100] max-h-60 w-72 overflow-y-auto rounded-xl border border-cyan-500/40 bg-[#0a0f1d]/98 p-2 font-mono text-xs text-slate-200 shadow-2xl">
                    {matchingIncidents.map((inc) => (
                      <button
                        key={inc.id}
                        type="button"
                        onClick={() => onSelectSearchIncident?.(inc)}
                        className="flex w-full items-center justify-between rounded-md px-2 py-1 text-left hover:bg-slate-800/80"
                      >
                        <span className="truncate text-cyan-200">{inc.name}</span>
                        <span className="ml-2 text-[9px] uppercase text-amber-300">{inc.severity}</span>
                      </button>
                    ))}
                    {searchingPlaces && (
                      <div className="px-2 py-1 text-[11px] text-slate-400">Querying geocoder...</div>
                    )}
                    {searchNotice && !searchingPlaces && (
                      <div className="px-2 py-1 text-[11px] text-amber-300">{searchNotice}</div>
                    )}
                    {placeResults.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => onSelectSearchPlace?.(p)}
                        className="flex w-full flex-col rounded-md px-2 py-1 text-left hover:bg-slate-800/80"
                      >
                        <span className="truncate font-semibold text-white">{p.name}</span>
                        <span className="truncate text-[10px] text-slate-400">
                          {[p.district, p.state, p.country].filter(Boolean).join(', ') || p.display_name}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
            </div>
          )}

          {commandCenterMode && onRefreshMap && (
            <button
              type="button"
              onClick={onRefreshMap}
              title="Refresh national map layers"
              aria-label="Refresh map"
              className="flex items-center space-x-1 h-8 px-2 rounded-lg bg-[#0e1629]/95 hover:bg-slate-900 border border-slate-700/80 hover:border-cyan-500/60 text-slate-200 font-mono text-[11px] font-semibold shadow-xl cursor-pointer whitespace-nowrap"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-cyan-400 ${mapLoading ? 'animate-spin' : ''}`} />
              <span className="hidden xl:inline">Refresh</span>
            </button>
          )}

          {allowAoiDraw && onSetDrawMode && (
            <>
              <button
                type="button"
                onClick={() => onSetDrawMode(drawMode === 'rectangle' ? 'none' : 'rectangle')}
                className={`flex items-center space-x-1 h-8 px-2 rounded-lg border font-mono text-[11px] font-semibold shadow-xl cursor-pointer whitespace-nowrap ${
                  drawMode === 'rectangle'
                    ? 'bg-cyan-950/95 border-cyan-400 text-cyan-200'
                    : 'bg-[#0e1629]/95 border-slate-700/80 text-slate-200 hover:border-cyan-500/60'
                }`}
              >
                <Square className="w-3.5 h-3.5 text-cyan-400" />
                <span>Box AOI</span>
              </button>
              <button
                type="button"
                onClick={() => onSetDrawMode(drawMode === 'polygon' ? 'none' : 'polygon')}
                className={`flex items-center space-x-1 h-8 px-2 rounded-lg border font-mono text-[11px] font-semibold shadow-xl cursor-pointer whitespace-nowrap ${
                  drawMode === 'polygon'
                    ? 'bg-cyan-950/95 border-cyan-400 text-cyan-200'
                    : 'bg-[#0e1629]/95 border-slate-700/80 text-slate-200 hover:border-cyan-500/60'
                }`}
              >
                <PenTool className="w-3.5 h-3.5 text-cyan-400" />
                <span>Polygon AOI</span>
              </button>
              {drawMode === 'polygon' && draftCount >= 3 && onFinishPolygon && (
                <button
                  type="button"
                  onClick={onFinishPolygon}
                  className="h-8 px-2.5 rounded-lg bg-emerald-700 hover:bg-emerald-600 text-white font-mono text-[11px] font-bold shadow-xl cursor-pointer whitespace-nowrap"
                >
                  Save AOI ({draftCount})
                </button>
              )}
            </>
          )}

          {allowCompare && onToggleCompare && (
            <button
              type="button"
              onClick={onToggleCompare}
              aria-pressed={compareMode}
              className={`flex items-center space-x-1 h-8 px-2 rounded-lg border font-mono text-[11px] font-semibold shadow-xl cursor-pointer whitespace-nowrap ${
                compareMode
                  ? 'bg-cyan-950/95 border-cyan-400 text-cyan-200'
                  : 'bg-[#0e1629]/95 border-slate-700/80 text-slate-200 hover:border-cyan-500/60'
              }`}
            >
              <SplitSquareHorizontal className="w-3.5 h-3.5 text-cyan-400" />
              <span>Before/After</span>
            </button>
          )}
        </div>
      </div>

      {/* Bottom-Left Collapsible Compact Map Legend */}
      <div className="pointer-events-none absolute bottom-2.5 left-2.5 z-[1000] flex items-end select-none">
        {/* Collapsible Tactical Map Legend */}
        <div className="pointer-events-auto relative">
          {showLegend && (
            <div
              data-testid="map-legend-panel"
              className="mb-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 bg-[#0a0f1d]/95 backdrop-blur-md px-3 py-1.5 rounded-lg border border-slate-700/80 text-[10px] font-mono text-slate-300 shadow-2xl"
            >
              <div className="flex items-center space-x-1">
                <span className="w-2.5 h-2.5 rounded-sm bg-[#8b1a1a] border border-slate-200/90" />
                <span>Affected Footprint</span>
              </div>
              <div className="flex items-center space-x-1">
                <span className="w-2.5 h-2.5 rounded bg-cyan-400 opacity-70" />
                <span>Flood SAR</span>
              </div>
              <div className="flex items-center space-x-1">
                <span className="w-2 h-2 rounded-full bg-red-500" />
                <span>Cut-Off Hamlet</span>
              </div>
              <div className="flex items-center space-x-1">
                <span className="w-2 h-2 rounded-full bg-amber-400" />
                <span>Bridge</span>
              </div>
              <div className="flex items-center space-x-1">
                <span className="w-3 h-0.5 bg-red-500 border-dashed" />
                <span>Blocked Road</span>
              </div>
              <div className="flex items-center space-x-1">
                <span className="w-3 h-0.5 bg-cyan-400" />
                <span>State Border</span>
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={() => setShowLegend((v) => !v)}
            aria-label="Toggle map legend"
            aria-expanded={showLegend}
            className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-md border font-mono text-[10px] font-semibold shadow-lg transition-all cursor-pointer backdrop-blur-md ${
              showLegend
                ? 'bg-cyan-950/95 border-cyan-500/60 text-cyan-200'
                : 'bg-[#0a0f1d]/90 border-slate-700/80 text-slate-300 hover:border-cyan-500/50 hover:text-white'
            }`}
          >
            <List className="w-3 h-3 text-cyan-400" />
            <span>Legend</span>
            <ChevronDown
              className={`w-3 h-3 text-slate-400 transition-transform ${
                showLegend ? 'rotate-180 text-cyan-400' : ''
              }`}
            />
          </button>
        </div>
      </div>
    </>
  );
};
