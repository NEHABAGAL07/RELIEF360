import React, { useState, useMemo, useCallback } from 'react';
import {
  Layers,
  X,
  RotateCcw,
  Search,
  ChevronDown,
  ChevronRight,
  AlertTriangle,
  Info,
} from 'lucide-react';
import type { LayerVisibility } from '../../types/mapTypes';
import { AnchoredPopover } from './AnchoredPopover';
import { normalizeBasemapId } from '../../services/basemapConfig';
import {
  DEFAULT_TACTICAL_LAYERS,
  LAYER_CATEGORIES,
  TACTICAL_LAYERS,
  type LayerCategoryKey,
  type TacticalLayerDefinition,
} from './tacticalLayerCatalog';

export { DEFAULT_TACTICAL_LAYERS, LAYER_CATEGORIES, TACTICAL_LAYERS };

export interface MapLayersPanelProps {
  isOpen: boolean;
  onClose: () => void;
  triggerRef: React.RefObject<HTMLElement | null>;
  layers: LayerVisibility;
  setLayers: React.Dispatch<React.SetStateAction<LayerVisibility>>;
  className?: string;
}

export const MapLayersPanel: React.FC<MapLayersPanelProps> = ({
  isOpen,
  onClose,
  triggerRef,
  layers,
  setLayers,
  className = '',
}) => {
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [selectedCategoryFilter, setSelectedCategoryFilter] = useState<string>('all');
  const [collapsedCategories, setCollapsedCategories] = useState<Record<string, boolean>>({});

  const handleResetDefaults = () => {
    setLayers(DEFAULT_TACTICAL_LAYERS);
  };

  const handleToggleLayer = (item: TacticalLayerDefinition) => {
    if (!item.available) return;

    if (item.isBasemap && item.basemapValue) {
      setLayers((prev) => ({ ...prev, basemap: normalizeBasemapId(item.basemapValue) }));
      return;
    }

    if (item.key) {
      const key = item.key;
      setLayers((prev) => ({
        ...prev,
        [key]: !prev[key],
      }));
    }
  };

  const toggleCategoryCollapse = (catId: string) => {
    setCollapsedCategories((prev) => ({
      ...prev,
      [catId]: !prev[catId],
    }));
  };

  const areAllCollapsed = useMemo(
    () => LAYER_CATEGORIES.every((c) => collapsedCategories[c.id]),
    [collapsedCategories]
  );

  const toggleAllCollapse = () => {
    const newState: Record<string, boolean> = {};
    const targetCollapsed = !areAllCollapsed;
    LAYER_CATEGORIES.forEach((c) => {
      newState[c.id] = targetCollapsed;
    });
    setCollapsedCategories(newState);
  };

  const toggleCategoryAll = (catId: LayerCategoryKey, enable: boolean) => {
    const catLayers = TACTICAL_LAYERS.filter((l) => l.category === catId && l.available && l.key);
    setLayers((prev) => {
      const updated: LayerVisibility = { ...prev };
      catLayers.forEach((l) => {
        if (l.key && l.key !== 'basemap') {
          (updated as unknown as Record<string, boolean>)[l.key] = enable;
        }
      });
      return updated;
    });
  };

  const filteredLayers = useMemo(() => {
    const q = searchQuery.toLowerCase().trim();
    return TACTICAL_LAYERS.filter((item) => {
      const matchesCategory =
        selectedCategoryFilter === 'all' || item.category === selectedCategoryFilter;
      const matchesSearch =
        !q ||
        item.label.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q) ||
        item.source.toLowerCase().includes(q);
      return matchesCategory && matchesSearch;
    });
  }, [searchQuery, selectedCategoryFilter]);

  const overlayStats = useMemo(() => {
    const availableOverlays = TACTICAL_LAYERS.filter((l) => !l.isBasemap && l.available);
    const enabledOverlays = availableOverlays.filter((l) => l.key && Boolean(layers[l.key]));
    return {
      enabled: enabledOverlays.length,
      available: availableOverlays.length,
    };
  }, [layers]);

  const getCategoryStats = useCallback(
    (catId: LayerCategoryKey) => {
      const catLayers = TACTICAL_LAYERS.filter((l) => l.category === catId);
      if (catId === 'basemaps') {
        return { active: 1, available: catLayers.filter((l) => l.available).length };
      }
      const available = catLayers.filter((l) => l.available && l.key);
      const active = available.filter((l) => l.key && Boolean(layers[l.key]));
      return { active: active.length, available: available.length };
    },
    [layers]
  );

  return (
    <AnchoredPopover
      isOpen={isOpen}
      onClose={onClose}
      triggerRef={triggerRef}
      placement="bottom-end"
      offset={8}
      minWidth={360}
      maxWidth={460}
      maxHeight={680}
      className={`border-cyan-500/40 shadow-2xl ${className}`}
    >
      {/* 1. PANEL HEADER */}
      <div className="p-3.5 border-b border-slate-800/90 bg-[#080d19]/90 flex items-center justify-between shrink-0">
        <div className="flex items-center space-x-2.5">
          <div className="p-1.5 rounded-lg bg-cyan-950/80 border border-cyan-500/50 text-cyan-400 shadow-xs">
            <Layers className="w-4 h-4" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h3 className="font-bold font-mono text-sm tracking-wide text-white uppercase">
                MAP LAYERS
              </h3>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-950 border border-cyan-700/80 text-cyan-300">
                Enabled {overlayStats.enabled} / {overlayStats.available}
              </span>
            </div>
            <p className="text-[10px] font-mono text-slate-400 mt-0.5">
              Tactical geospatial analysis &amp; situational overlays
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-1.5">
          <button
            type="button"
            onClick={handleResetDefaults}
            className="p-1.5 rounded-md bg-slate-900/90 hover:bg-slate-800 border border-slate-700/80 text-slate-400 hover:text-cyan-300 transition-colors cursor-pointer"
            title="Reset to default operational layer configuration"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-md bg-slate-900/90 hover:bg-slate-800 border border-slate-700/80 text-slate-400 hover:text-white transition-colors cursor-pointer"
            title="Close Map Layers (Esc)"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* 2. SEARCH & QUICK FILTER TOOLBAR */}
      <div className="px-3.5 py-2.5 border-b border-slate-800/80 bg-[#070b14]/70 space-y-2 shrink-0">
        <div className="relative flex items-center">
          <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search layers (e.g. SAR, flood, hospitals, routes)..."
            className="w-full h-8 pl-8 pr-7 bg-slate-900/90 border border-slate-800 rounded-md text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/80 focus:ring-1 focus:ring-cyan-500/50 transition-all"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery('')}
              className="absolute right-2 text-slate-500 hover:text-slate-300 p-0.5 cursor-pointer"
              title="Clear search query"
            >
              <X className="w-3 h-3" />
            </button>
          )}
        </div>

        <div className="flex items-center justify-between text-[11px] font-mono">
          <div className="flex items-center space-x-1 overflow-x-auto custom-scrollbar pb-0.5 max-w-[280px]">
            <button
              type="button"
              onClick={() => setSelectedCategoryFilter('all')}
              className={`px-2 py-0.5 rounded text-[10px] font-medium transition-all shrink-0 cursor-pointer ${
                selectedCategoryFilter === 'all'
                  ? 'bg-cyan-950 border border-cyan-500/70 text-cyan-200 font-bold'
                  : 'bg-slate-900/80 border border-slate-800 text-slate-400 hover:text-slate-200'
              }`}
            >
              All ({TACTICAL_LAYERS.length})
            </button>
            {LAYER_CATEGORIES.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setSelectedCategoryFilter(cat.id)}
                className={`px-2 py-0.5 rounded text-[10px] font-medium transition-all shrink-0 cursor-pointer ${
                  selectedCategoryFilter === cat.id
                    ? 'bg-cyan-950 border border-cyan-500/70 text-cyan-200 font-bold'
                    : 'bg-slate-900/80 border border-slate-800 text-slate-400 hover:text-slate-200'
                }`}
              >
                {cat.label.split(' ')[0]}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={toggleAllCollapse}
            className="text-[10px] text-cyan-400 hover:text-cyan-300 underline font-semibold cursor-pointer shrink-0 ml-2"
          >
            {areAllCollapsed ? 'Expand All' : 'Collapse All'}
          </button>
        </div>
      </div>

      {/* 3. LAYER CATEGORIES & TOGGLES */}
      <div className="flex-1 overflow-y-auto custom-scrollbar p-3 space-y-3 font-sans">
        {filteredLayers.length === 0 ? (
          <div className="p-8 text-center text-slate-400 font-mono text-xs">
            <AlertTriangle className="w-6 h-6 text-amber-400/80 mx-auto mb-2" />
            <p className="font-bold text-slate-300">No matching layers found</p>
            <p className="text-[11px] text-slate-500 mt-1">
              No tactical layer matches &quot;{searchQuery}&quot;
            </p>
            <button
              type="button"
              onClick={() => {
                setSearchQuery('');
                setSelectedCategoryFilter('all');
              }}
              className="mt-3 px-3 py-1 rounded bg-cyan-950 hover:bg-cyan-900 border border-cyan-700 text-cyan-300 text-xs font-bold transition-all cursor-pointer"
            >
              Clear filters
            </button>
          </div>
        ) : (
          LAYER_CATEGORIES.map((category) => {
            const catLayers = filteredLayers.filter((l) => l.category === category.id);
            if (catLayers.length === 0) return null;

            const isCollapsed = Boolean(collapsedCategories[category.id]);
            const stats = getCategoryStats(category.id);
            const Icon = category.icon;

            return (
              <div
                key={category.id}
                className="rounded-lg border border-slate-800/90 bg-[#070d1a]/80 overflow-hidden shadow-xs transition-colors hover:border-slate-700/80"
              >
                <div
                  className="px-3 py-2 bg-[#091122]/90 flex items-center justify-between cursor-pointer select-none hover:bg-[#0c162d] transition-colors"
                  onClick={() => toggleCategoryCollapse(category.id)}
                >
                  <div className="flex items-center space-x-2 min-w-0">
                    <Icon className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
                    <span className="font-bold font-mono text-xs text-slate-100 uppercase tracking-wide truncate">
                      {category.label}
                    </span>
                    <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-slate-900 border border-slate-700/80 text-cyan-300 font-bold shrink-0">
                      {category.isExclusive
                        ? `${stats.active} selected`
                        : `${stats.active}/${stats.available} active`}
                    </span>
                  </div>

                  <div className="flex items-center space-x-2 shrink-0">
                    {!category.isExclusive && !isCollapsed && (
                      <div className="flex items-center space-x-1" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          onClick={() => toggleCategoryAll(category.id, true)}
                          className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-slate-800 hover:bg-cyan-950 text-slate-300 hover:text-cyan-200 border border-slate-700 transition-colors cursor-pointer"
                          title={`Enable all available ${category.label} layers`}
                        >
                          All
                        </button>
                        <button
                          type="button"
                          onClick={() => toggleCategoryAll(category.id, false)}
                          className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-slate-800 hover:bg-red-950 text-slate-300 hover:text-red-300 border border-slate-700 transition-colors cursor-pointer"
                          title={`Disable all ${category.label} layers`}
                        >
                          None
                        </button>
                      </div>
                    )}

                    {isCollapsed ? (
                      <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
                    ) : (
                      <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                    )}
                  </div>
                </div>

                {!isCollapsed && (
                  <div className="p-2 space-y-1.5 divide-y divide-slate-800/40">
                    {catLayers.map((layer) => {
                      const isBasemap = Boolean(layer.isBasemap);
                      const isBasemapActive =
                        isBasemap &&
                        normalizeBasemapId(layers.basemap) === normalizeBasemapId(layer.basemapValue);
                      const isOverlayActive =
                        Boolean(layer.key && layers[layer.key]) && layer.available;
                      const isActive = isBasemap ? isBasemapActive : isOverlayActive;

                      return (
                        <div
                          key={layer.id}
                          onClick={() => handleToggleLayer(layer)}
                          className={`pt-1.5 first:pt-0 p-2 rounded-md transition-all cursor-pointer flex items-start justify-between space-x-2.5 ${
                            !layer.available
                              ? 'opacity-55 hover:bg-transparent cursor-not-allowed'
                              : isActive
                              ? 'bg-cyan-950/30 border border-cyan-500/30'
                              : 'hover:bg-slate-900/60 border border-transparent'
                          }`}
                        >
                          <div className="flex items-start space-x-2.5 min-w-0 flex-1">
                            <div
                              className="w-3 h-3 rounded-xs shrink-0 mt-0.5 flex items-center justify-center border shadow-xs"
                              style={{
                                backgroundColor: layer.available ? layer.color : '#334155',
                                borderColor: layer.available ? layer.color : '#475569',
                              }}
                              title={`Legend color: ${layer.color}`}
                            />

                            <div className="min-w-0 flex-1">
                              <div className="flex items-center space-x-2 flex-wrap">
                                <span
                                  className={`text-xs font-semibold leading-tight ${
                                    isActive ? 'text-cyan-200 font-bold' : 'text-slate-200'
                                  }`}
                                >
                                  {layer.label}
                                </span>

                                {layer.available ? (
                                  <span
                                    className={`text-[9px] font-mono px-1 py-0.2 rounded font-bold uppercase ${
                                      layer.status === 'live'
                                        ? 'bg-emerald-950 text-emerald-300 border border-emerald-800'
                                        : layer.status === 'computed'
                                        ? 'bg-cyan-950 text-cyan-300 border border-cyan-800'
                                        : 'bg-slate-800 text-slate-400 border border-slate-700'
                                    }`}
                                  >
                                    {layer.status}
                                  </span>
                                ) : (
                                  <span className="text-[9px] font-mono px-1 py-0.2 rounded font-bold bg-amber-950 text-amber-300 border border-amber-800 uppercase">
                                    {layer.unavailableReason?.includes('Coming soon')
                                      ? 'Coming soon'
                                      : 'Data unavailable'}
                                  </span>
                                )}
                              </div>

                              <p className="text-[11px] text-slate-400 mt-0.5 leading-snug">
                                {layer.description}
                              </p>

                              <div className="flex items-center space-x-2 mt-1 text-[10px] font-mono text-slate-400">
                                <span className="truncate max-w-[200px]">{layer.source}</span>
                                {layer.confidence && (
                                  <>
                                    <span>•</span>
                                    <span className="text-cyan-400/90 truncate">{layer.confidence}</span>
                                  </>
                                )}
                              </div>

                              {!layer.available && layer.unavailableReason && (
                                <p className="text-[10px] font-mono text-amber-400/90 mt-1 flex items-center space-x-1">
                                  <Info className="w-3 h-3 shrink-0" />
                                  <span>{layer.unavailableReason}</span>
                                </p>
                              )}
                            </div>
                          </div>

                          <div className="shrink-0 pt-0.5">
                            {isBasemap ? (
                              <div
                                className={`w-4 h-4 rounded-full border flex items-center justify-center transition-all ${
                                  isActive
                                    ? 'border-cyan-400 bg-cyan-500 shadow-sm shadow-cyan-500/50'
                                    : 'border-slate-600 bg-slate-900'
                                }`}
                              >
                                {isActive && <div className="w-1.5 h-1.5 rounded-full bg-slate-950" />}
                              </div>
                            ) : (
                              <button
                                type="button"
                                disabled={!layer.available}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleToggleLayer(layer);
                                }}
                                className={`w-9 h-5 rounded-full transition-colors relative focus:outline-none focus:ring-1 focus:ring-cyan-400 cursor-pointer ${
                                  !layer.available
                                    ? 'bg-slate-800/80 cursor-not-allowed opacity-60'
                                    : isActive
                                    ? 'bg-cyan-500 shadow-xs shadow-cyan-500/40'
                                    : 'bg-slate-800 hover:bg-slate-700'
                                }`}
                                role="switch"
                                aria-checked={isActive}
                                aria-label={`Toggle ${layer.label}`}
                              >
                                <span
                                  className={`block w-3.5 h-3.5 rounded-full bg-white transition-transform ${
                                    isActive ? 'translate-x-4.5 bg-slate-950' : 'translate-x-0.5 bg-slate-400'
                                  }`}
                                />
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* 4. FOOTER STATUS BAR */}
      <div className="p-3 border-t border-slate-800/90 bg-[#070b16]/90 flex items-center justify-between text-[11px] font-mono text-slate-400 shrink-0 select-none">
        <div className="flex items-center space-x-2">
          <span className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse" />
          <span>
            Basemap: <strong className="text-slate-200 capitalize">{layers.basemap}</strong>
          </span>
          <span>•</span>
          <span>
            Active Overlays: <strong className="text-cyan-300">{overlayStats.enabled}</strong> /{' '}
            {overlayStats.available}
          </span>
        </div>

        <button
          type="button"
          onClick={handleResetDefaults}
          className="text-[10px] text-cyan-400 hover:text-cyan-300 font-semibold underline cursor-pointer"
        >
          Reset Defaults
        </button>
      </div>
    </AnchoredPopover>
  );
};
