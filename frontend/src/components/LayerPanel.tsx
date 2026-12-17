import React from 'react';
import { Eye, EyeOff, Layers, Sliders } from 'lucide-react';

export interface LayerDef {
  id: string;
  label: string;
  color: string;
  group: 'hazard' | 'infrastructure' | 'operations' | 'preparedness';
}

export const MAP_LAYERS: LayerDef[] = [
  { id: 'flood', label: 'Flood Extent', color: '#2563eb', group: 'hazard' },
  { id: 'buildings', label: 'Buildings', color: '#64748b', group: 'infrastructure' },
  { id: 'affected_buildings', label: 'Potentially Affected Buildings', color: '#a78bfa', group: 'infrastructure' },
  { id: 'roads', label: 'Road Network', color: '#94a3b8', group: 'infrastructure' },
  { id: 'blocked_roads', label: 'Blocked / Damaged Roads', color: '#ef4444', group: 'infrastructure' },
  { id: 'bridges', label: 'Bridges', color: '#22d3ee', group: 'infrastructure' },
  { id: 'settlements', label: 'Settlements', color: '#e2e8f0', group: 'infrastructure' },
  { id: 'isolated_settlements', label: 'Isolated Settlements', color: '#ef4444', group: 'operations' },
  { id: 'hospitals', label: 'Hospitals', color: '#22c55e', group: 'operations' },
  { id: 'shelters', label: 'Relief Shelters', color: '#10b981', group: 'operations' },
  { id: 'rescue_teams', label: 'Rescue Teams', color: '#06b6d4', group: 'operations' },
  { id: 'rescue_routes', label: 'Primary Rescue Routes', color: '#38bdf8', group: 'operations' },
  { id: 'alternate_routes', label: 'Alternate Routes', color: '#a855f7', group: 'operations' },
  { id: 'vulnerability', label: 'Susceptibility Zones (Pre-Disaster)', color: '#a78bfa', group: 'preparedness' },
];

export const COMMAND_CENTER_LAYERS: LayerDef[] = [
  { id: 'active_disasters', label: 'Active Disasters', color: '#ef4444', group: 'hazard' },
  { id: 'flood_risk', label: 'Flood Risk', color: '#2563eb', group: 'hazard' },
  { id: 'cyclone_alerts', label: 'Cyclone Alerts', color: '#06b6d4', group: 'hazard' },
  { id: 'earthquake_activity', label: 'Earthquake Activity', color: '#f97316', group: 'hazard' },
  { id: 'landslide_risk', label: 'Landslide Risk', color: '#eab308', group: 'hazard' },
  { id: 'fire_incidents', label: 'Fire Incidents', color: '#fb7185', group: 'hazard' },
  { id: 'rescue_locations', label: 'Rescue Locations', color: '#22d3ee', group: 'operations' },
  { id: 'relief_shelters', label: 'Relief Shelters', color: '#10b981', group: 'operations' },
  { id: 'hospitals', label: 'Hospitals', color: '#22c55e', group: 'operations' },
  { id: 'population_exposure', label: 'Population Exposure', color: '#c084fc', group: 'infrastructure' },
  { id: 'admin_boundaries', label: 'State / District Boundaries', color: '#38bdf8', group: 'preparedness' },
  { id: 'satellite_footprints', label: 'Satellite Footprints', color: '#94a3b8', group: 'preparedness' },
];

interface LayerPanelProps {
  visibleLayers: Record<string, boolean>;
  layerCounts: Record<string, number>;
  layerStatus: Record<string, string>;
  floodOpacity: number;
  onToggleLayer: (id: string) => void;
  onFloodOpacityChange: (val: number) => void;
  layers?: LayerDef[];
}

export const LayerPanel: React.FC<LayerPanelProps> = ({
  visibleLayers,
  layerCounts,
  layerStatus,
  floodOpacity,
  onToggleLayer,
  onFloodOpacityChange,
  layers = MAP_LAYERS,
}) => {
  return (
    <div className="flex flex-col gap-2 rounded border border-[#1c2c5c] bg-[#081126]/95 p-2.5 text-xs backdrop-blur-sm">
      <div className="flex items-center justify-between border-b border-[#1c2c5c] pb-1.5">
        <span className="flex items-center gap-1.5 font-semibold tracking-wide text-slate-200 uppercase text-[11px]">
          <Layers className="h-3.5 w-3.5 text-cyan-400" />
          Layers &amp; Legend
        </span>
      </div>

      <div className="flex items-center gap-2 rounded bg-[#0e1a38] px-2 py-1.5">
        <Sliders className="h-3.5 w-3.5 shrink-0 text-blue-400" />
        <label htmlFor="flood-opacity" className="text-[11px] text-slate-300 whitespace-nowrap">
          Flood Opacity
        </label>
        <input
          id="flood-opacity"
          type="range"
          min={0.1}
          max={0.95}
          step={0.05}
          value={floodOpacity}
          onChange={(e) => onFloodOpacityChange(Number(e.target.value))}
          className="h-1.5 w-full accent-blue-500"
        />
        <span className="w-8 text-right font-mono text-[10px] text-slate-400">
          {Math.round(floodOpacity * 100)}%
        </span>
      </div>

      <div className="max-h-64 space-y-1 overflow-y-auto pr-1">
        {layers.map((layer) => {
          const active = !!visibleLayers[layer.id];
          const count = layerCounts[layer.id];
          const st = layerStatus[layer.id];
          return (
            <button
              key={layer.id}
              type="button"
              onClick={() => onToggleLayer(layer.id)}
              aria-pressed={active}
              className={`flex w-full items-center justify-between rounded px-2 py-1 text-left transition-colors ${
                active
                  ? 'bg-[#132542] text-slate-100'
                  : 'text-slate-400 hover:bg-[#0e1a38] hover:text-slate-200'
              }`}
            >
              <span className="flex items-center gap-2 truncate">
                <span
                  className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm border border-white/20"
                  style={{ backgroundColor: layer.color }}
                />
                <span className="truncate">{layer.label}</span>
              </span>
              <span className="ml-2 flex items-center gap-1.5 shrink-0">
                {st === 'loading' ? (
                  <span className="text-[10px] text-cyan-400">...</span>
                ) : st === 'error' ? (
                  <span className="text-[10px] text-red-400">err</span>
                ) : count !== undefined ? (
                  <span className="font-mono text-[10px] text-slate-400">{count}</span>
                ) : null}
                {active ? (
                  <Eye className="h-3.5 w-3.5 text-cyan-400" />
                ) : (
                  <EyeOff className="h-3.5 w-3.5 text-slate-600" />
                )}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
};
