import React, { useState, useEffect, useRef } from 'react';
import { Layers, Eye, EyeOff, ChevronDown, X, ExternalLink } from 'lucide-react';
import type { LayerVisibility } from '../../types/mapTypes';
import { MapLayersPanel } from './MapLayersPanel';

interface LayerControlProps {
  layers: LayerVisibility;
  setLayers: React.Dispatch<React.SetStateAction<LayerVisibility>>;
  inline?: boolean;
}

export const LayerControl: React.FC<LayerControlProps> = ({
  layers,
  setLayers,
  inline = false,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [showFullDrawer, setShowFullDrawer] = useState(false);
  const controlRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isOpen) return;
    const handleClickOutside = (e: MouseEvent) => {
      if (controlRef.current && !controlRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen]);

  const toggle = (key: keyof LayerVisibility) => {
    setLayers((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const layerItems: { key: keyof LayerVisibility; label: string; color: string }[] = [
    { key: 'stateBoundaries', label: 'India State Borders & Labels', color: 'bg-indigo-400' },
    { key: 'floodExtent', label: 'Flood Inundation Extent', color: 'bg-cyan-500' },
    { key: 'floodSeverity', label: 'Severity Gradients (SAR)', color: 'bg-blue-600' },
    { key: 'settlements', label: 'Settlements & Villages', color: 'bg-emerald-400' },
    { key: 'isolatedOnly', label: 'Highlight Cut-Off Zones', color: 'bg-red-500' },
    { key: 'bridges', label: 'River Bridges & Status', color: 'bg-amber-400' },
    { key: 'roads', label: 'Road Infrastructure', color: 'bg-orange-400' },
    { key: 'blockedRoads', label: 'Debris-Blocked Routes', color: 'bg-rose-500' },
    { key: 'hospitals', label: 'Hospitals & Triage', color: 'bg-teal-400' },
    { key: 'shelters', label: 'Relief Shelters & Camps', color: 'bg-emerald-300' },
    { key: 'rescueTeams', label: 'Rescue Teams (GPS)', color: 'bg-purple-400' },
    { key: 'routes', label: 'Primary Rescue Routes', color: 'bg-blue-400' },
    { key: 'alternateRoutes', label: 'Alternate Detour Routes', color: 'bg-emerald-500' },
    { key: 'floodPath', label: 'Downstream DEM Corridor', color: 'bg-yellow-400' },
  ];

  const activeCount = Object.entries(layers).filter(
    ([k, v]) => k !== 'basemap' && k !== 'satellite' && Boolean(v)
  ).length;

  return (
    <>
      <div
        ref={controlRef}
        className={`${
          inline ? 'relative' : 'absolute top-4 left-4'
        } z-[1000] select-none text-xs`}
      >
        {!isOpen ? (
          <button
            type="button"
            onClick={() => setIsOpen(true)}
            className="flex items-center space-x-1.5 h-8 px-2.5 rounded-lg bg-[#0e1629]/95 hover:bg-slate-900 border border-cyan-500/50 hover:border-cyan-400 text-slate-100 font-mono shadow-xl transition-all cursor-pointer backdrop-blur-md whitespace-nowrap"
            title="Toggle Tactical Layer Panel"
          >
            <Layers className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
            <span className="font-bold text-[11px] tracking-wide">MAP LAYERS</span>
            <span className="text-[10px] bg-cyan-950 text-cyan-300 px-1.5 rounded border border-cyan-800 font-bold">
              {activeCount}
            </span>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
          </button>
        ) : (
          <div className="bg-[#0a0f1d]/98 backdrop-blur-md border border-cyan-500/40 rounded-xl p-3 shadow-2xl w-68 max-h-[calc(100vh-240px)] overflow-y-auto custom-scrollbar animate-scaleIn">
            <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-800">
              <div className="flex items-center space-x-2 font-bold text-slate-100 font-mono uppercase tracking-wide">
                <Layers className="w-4 h-4 text-cyan-400" />
                <span>Tactical Map Layers</span>
              </div>
              <div className="flex items-center space-x-1">
                <span className="text-[10px] font-mono text-cyan-300 font-bold mr-1">
                  {activeCount} Active
                </span>
                <button
                  type="button"
                  onClick={() => setIsOpen(false)}
                  aria-label="Close tactical layers"
                  className="p-1 rounded hover:bg-slate-800 text-slate-400 hover:text-white transition-all cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="space-y-1">
              {layerItems.map((item) => {
                const isActive = Boolean(layers[item.key]);
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => toggle(item.key)}
                    className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg transition-all text-left ${
                      isActive
                        ? 'bg-cyan-950/70 text-slate-100 border border-cyan-500/40'
                        : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
                    }`}
                  >
                    <div className="flex items-center space-x-2 min-w-0">
                      <span
                        className={`w-2 h-2 rounded-full shrink-0 ${item.color} ${
                          isActive ? 'ring-2 ring-white/30' : 'opacity-40'
                        }`}
                      />
                      <span className="text-[11px] font-medium truncate font-mono">{item.label}</span>
                    </div>
                    {isActive ? (
                      <Eye className="w-3.5 h-3.5 text-cyan-400 shrink-0 ml-1" />
                    ) : (
                      <EyeOff className="w-3.5 h-3.5 text-slate-600 shrink-0 ml-1" />
                    )}
                  </button>
                );
              })}
            </div>

            <div className="mt-2.5 pt-2 border-t border-slate-800/80 flex items-center justify-between text-[10px] font-mono text-slate-400 px-1">
              <button
                type="button"
                onClick={() => {
                  setIsOpen(false);
                  setShowFullDrawer(true);
                }}
                className="text-cyan-400 hover:text-cyan-300 font-bold flex items-center space-x-1 transition-colors cursor-pointer"
              >
                <span>Full Categorized Drawer</span>
                <ExternalLink className="w-3 h-3" />
              </button>
              <span className="text-emerald-400">ESRI Hybrid</span>
            </div>
          </div>
        )}
      </div>

      <MapLayersPanel
        isOpen={showFullDrawer}
        onClose={() => setShowFullDrawer(false)}
        triggerRef={controlRef}
        layers={layers}
        setLayers={setLayers}
      />
    </>
  );
};
