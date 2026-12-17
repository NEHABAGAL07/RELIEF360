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
  {
    id: 'affected_buildings',
    label: 'Potentially Affected Buildings',
    color: '#a855f7',
    group: 'infrastructure',
  },
  { id: 'roads', label: 'Road Network', color: '#94a3b8', group: 'infrastructure' },
  { id: 'blocked_roads', label: 'Blocked / Damaged Roads', color: '#ef4444', group: 'infrastructure' },
  { id: 'bridges', label: 'Bridges', color: '#06b6d4', group: 'infrastructure' },
  { id: 'settlements', label: 'Settlements', color: '#475569', group: 'infrastructure' },
  { id: 'isolated_settlements', label: 'Isolated Settlements', color: '#ef4444', group: 'operations' },
  { id: 'hospitals', label: 'Hospitals', color: '#16a34a', group: 'operations' },
  { id: 'schools', label: 'Schools', color: '#0ea5e9', group: 'operations' },
  { id: 'shelters', label: 'Relief Shelters', color: '#10b981', group: 'operations' },
  { id: 'government', label: 'Government Buildings', color: '#f59e0b', group: 'infrastructure' },
  { id: 'critical_infra', label: 'Critical Infrastructure', color: '#f97316', group: 'infrastructure' },
  { id: 'rescue_teams', label: 'Rescue Teams', color: '#06b6d4', group: 'operations' },
  { id: 'rescue_routes', label: 'Primary Rescue Routes', color: '#0284c7', group: 'operations' },
  { id: 'alternate_routes', label: 'Alternate Routes', color: '#9333ea', group: 'operations' },
  {
    id: 'vulnerability',
    label: 'Susceptibility Zones (Pre-Disaster)',
    color: '#8b5cf6',
    group: 'preparedness',
  },
];

export const COMMAND_CENTER_LAYERS: LayerDef[] = [
  { id: 'active_disasters', label: 'Active Disasters', color: '#ef4444', group: 'hazard' },
  { id: 'flood_risk', label: 'Flood Risk', color: '#2563eb', group: 'hazard' },
  { id: 'cyclone_alerts', label: 'Cyclone Alerts', color: '#06b6d4', group: 'hazard' },
  { id: 'earthquake_activity', label: 'Earthquake Activity', color: '#f97316', group: 'hazard' },
  { id: 'landslide_risk', label: 'Landslide Risk', color: '#eab308', group: 'hazard' },
  { id: 'fire_incidents', label: 'Fire Incidents', color: '#fb7185', group: 'hazard' },
  { id: 'rescue_locations', label: 'Rescue Locations', color: '#06b6d4', group: 'operations' },
  { id: 'relief_shelters', label: 'Relief Shelters', color: '#10b981', group: 'operations' },
  { id: 'hospitals', label: 'Hospitals', color: '#16a34a', group: 'operations' },
  { id: 'population_exposure', label: 'Population Exposure', color: '#a855f7', group: 'infrastructure' },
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
    <div className="r360-panel flex flex-col gap-2.5 rounded-lg p-3 text-xs backdrop-blur-md">
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
        <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
          <Layers className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          <span>GIS Layers</span>
        </div>
        <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
          {layers.filter((l) => visibleLayers[l.id]).length}/{layers.length} on
        </span>
      </div>

      <div className="flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5">
        <Sliders className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
        <span className="text-[11px] text-[var(--text-secondary)]">Flood opacity</span>
        <input
          type="range"
          min={15}
          max={90}
          value={Math.round(floodOpacity * 100)}
          onChange={(e) => onFloodOpacityChange(Number(e.target.value) / 100)}
          className="h-1 flex-1 cursor-pointer accent-sky-600 dark:accent-sky-400"
        />
        <span className="w-8 text-right font-mono-data text-[10px] text-[var(--text-muted)]">
          {Math.round(floodOpacity * 100)}%
        </span>
      </div>

      <div className="max-h-64 space-y-0.5 overflow-y-auto pr-0.5">
        {layers.map((layer) => {
          const on = Boolean(visibleLayers[layer.id]);
          const count = layerCounts[layer.id];
          const status = layerStatus[layer.id];
          return (
            <button
              key={layer.id}
              onClick={() => onToggleLayer(layer.id)}
              className={`flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left transition-colors duration-150 ${
                on
                  ? 'bg-[var(--bg-hover)] text-[var(--text-primary)]'
                  : 'text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-secondary)]'
              }`}
            >
              <div className="flex min-w-0 items-center gap-2">
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-sm ring-1 ring-black/10 dark:ring-white/15"
                  style={{ backgroundColor: layer.color, opacity: on ? 1 : 0.35 }}
                />
                <span className="truncate text-[11px] font-medium">{layer.label}</span>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                {count !== undefined && (
                  <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                    {count}
                  </span>
                )}
                {status === 'unavailable' && (
                  <span className="rounded bg-amber-100 px-1 text-[9px] font-medium text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                    N/A
                  </span>
                )}
                {on ? (
                  <Eye className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                ) : (
                  <EyeOff className="h-3.5 w-3.5 text-[var(--text-muted)] opacity-60" />
                )}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
};
