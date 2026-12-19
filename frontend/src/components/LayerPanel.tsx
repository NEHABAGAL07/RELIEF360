import React from 'react';
import { Eye, EyeOff, Layers, Sliders } from 'lucide-react';
import { useTheme } from '../context/ThemeContext';

const DARK_LAYER_SWATCHES: Record<string, string> = {
  flood: '#6866FF',
  buildings: '#9699C2',
  affected_buildings: '#FF7A85',
  roads: '#9699C2',
  blocked_roads: '#FF7A85',
  bridges: '#B8B8FF',
  settlements: '#C9E8FF',
  isolated_settlements: '#FF7A85',
  hospitals: '#C9E8FF',
  schools: '#B8B8FF',
  shelters: '#B9F0D7',
  government: '#B8B8FF',
  critical_infra: '#FF7A85',
  rescue_teams: '#B9F0D7',
  rescue_routes: '#6866FF',
  alternate_routes: '#B8B8FF',
  vulnerability: '#6866FF',
  active_disasters: '#FF7A85',
  flood_risk: '#6866FF',
  cyclone_alerts: '#FF7A85',
  earthquake_activity: '#FF7A85',
  landslide_risk: '#F2C97D',
  fire_incidents: '#FF7A85',
  rescue_locations: '#B9F0D7',
  relief_shelters: '#B9F0D7',
  population_exposure: '#9699C2',
  admin_boundaries: '#B8B8FF',
  satellite_footprints: '#9699C2',
};

export interface LayerDef {
  id: string;
  label: string;
  color: string;
  group: 'hazard' | 'infrastructure' | 'operations' | 'preparedness';
}

export const MAP_LAYERS: LayerDef[] = [
  { id: 'flood', label: 'Flood Extent', color: '#24563B', group: 'hazard' },
  { id: 'buildings', label: 'Buildings', color: '#A5AAA6', group: 'infrastructure' },
  {
    id: 'affected_buildings',
    label: 'Potentially Affected Buildings',
    color: '#8F252D',
    group: 'infrastructure',
  },
  { id: 'roads', label: 'Road Network', color: '#A5AAA6', group: 'infrastructure' },
  { id: 'blocked_roads', label: 'Blocked / Damaged Roads', color: '#8F252D', group: 'infrastructure' },
  { id: 'bridges', label: 'Bridges', color: '#202321', group: 'infrastructure' },
  { id: 'settlements', label: 'Settlements', color: '#F5F5F2', group: 'infrastructure' },
  { id: 'isolated_settlements', label: 'Isolated Settlements', color: '#8F252D', group: 'operations' },
  { id: 'hospitals', label: 'Hospitals', color: '#FFFFFF', group: 'operations' },
  { id: 'schools', label: 'Schools', color: '#A5AAA6', group: 'operations' },
  { id: 'shelters', label: 'Relief Shelters', color: '#24563B', group: 'operations' },
  { id: 'government', label: 'Government Buildings', color: '#202321', group: 'infrastructure' },
  { id: 'critical_infra', label: 'Critical Infrastructure', color: '#8F252D', group: 'infrastructure' },
  { id: 'rescue_teams', label: 'Rescue Teams', color: '#183D2B', group: 'operations' },
  { id: 'rescue_routes', label: 'Primary Rescue Routes', color: '#24563B', group: 'operations' },
  { id: 'alternate_routes', label: 'Alternate Routes', color: '#A5AAA6', group: 'operations' },
  {
    id: 'vulnerability',
    label: 'Susceptibility Zones (Pre-Disaster)',
    color: '#183D2B',
    group: 'preparedness',
  },
];

export const COMMAND_CENTER_LAYERS: LayerDef[] = [
  { id: 'active_disasters', label: 'Active Disasters', color: '#8F252D', group: 'hazard' },
  { id: 'flood_risk', label: 'Flood Risk', color: '#24563B', group: 'hazard' },
  { id: 'cyclone_alerts', label: 'Cyclone Alerts', color: '#8F252D', group: 'hazard' },
  { id: 'earthquake_activity', label: 'Earthquake Activity', color: '#8F252D', group: 'hazard' },
  { id: 'landslide_risk', label: 'Landslide Risk', color: '#202321', group: 'hazard' },
  { id: 'fire_incidents', label: 'Fire Incidents', color: '#8F252D', group: 'hazard' },
  { id: 'rescue_locations', label: 'Rescue Locations', color: '#183D2B', group: 'operations' },
  { id: 'relief_shelters', label: 'Relief Shelters', color: '#F5F5F2', group: 'operations' },
  { id: 'hospitals', label: 'Hospitals', color: '#FFFFFF', group: 'operations' },
  { id: 'population_exposure', label: 'Population Exposure', color: '#A5AAA6', group: 'infrastructure' },
  { id: 'admin_boundaries', label: 'State / District Boundaries', color: '#24563B', group: 'preparedness' },
  { id: 'satellite_footprints', label: 'Satellite Footprints', color: '#A5AAA6', group: 'preparedness' },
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
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === 'dark';
  return (
    <div className="r360-panel flex flex-col gap-2.5 rounded-lg p-3 text-xs backdrop-blur-md">
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
        <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
          <Layers className="h-3.5 w-3.5 text-[var(--accent-text)]" />
          <span>GIS Layers</span>
        </div>
        <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
          {layers.filter((l) => visibleLayers[l.id]).length}/{layers.length} on
        </span>
      </div>

      <div className="flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5">
        <Sliders className="h-3.5 w-3.5 text-[var(--accent-text)]" />
        <span className="text-[11px] text-[var(--text-secondary)]">Flood opacity</span>
        <input
          type="range"
          min={15}
          max={90}
          value={Math.round(floodOpacity * 100)}
          onChange={(e) => onFloodOpacityChange(Number(e.target.value) / 100)}
          className="h-1 flex-1 cursor-pointer accent-[var(--accent-primary)]"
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
                  style={{
                    backgroundColor: isDark ? DARK_LAYER_SWATCHES[layer.id] || layer.color : layer.color,
                    opacity: on ? 1 : 0.35,
                  }}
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
                  <span className="r360-badge-warning rounded px-1 text-[9px] font-medium">
                    N/A
                  </span>
                )}
                {on ? (
                  <Eye className="h-3.5 w-3.5 text-[var(--accent-text)]" />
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
