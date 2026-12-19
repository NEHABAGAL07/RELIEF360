import React from 'react';
import {
  Polygon,
  Polyline,
  Marker,
  Popup,
  Tooltip,
  GeoJSON,
} from 'react-leaflet';
import type {
  AffectedAreaPolygon,
  Bridge,
  FloodPolygon,
  InfrastructureAsset,
  LayerVisibility,
  MapDisasterEvent,
  NationalPolygonFeature,
  RescueTeam,
  RoadSegment,
  Route,
  Settlement,
} from '../../types/mapTypes';
import type { NationalIncidentMarkerDetail } from '../../types/relief360';
import {
  INDIA_STATE_BOUNDARIES_GEOJSON,
  OPERATIONAL_DISTRICTS,
} from '../../data/indiaStateBoundaries';
import {
  TERRAIN_LANDMARKS,
  createCustomIcon,
  createIncidentMarkerIcon,
  createTerrainIcon,
} from './terrainLandmarksAndIcons';
import { AffectedAreaLayers } from './AffectedAreaLayers';

interface MapOverlayLayersProps {
  layers: LayerVisibility;
  hasSelectedIncident?: boolean;
  activeIncident?: MapDisasterEvent | null;
  floodPolygons: FloodPolygon[];
  affectedAreas?: AffectedAreaPolygon[];
  floodPathCoordinates?: number[][];
  roads: RoadSegment[];
  routes: Route[];
  bridges: Bridge[];
  settlements: Settlement[];
  teams: RescueTeam[];
  assets: InfrastructureAsset[];
  nationalIncidents?: NationalIncidentMarkerDetail[];
  nationalPolygons?: NationalPolygonFeature[];
  aoiDraftPoints?: [number, number][];
  onSelectItem: (item: { type: string; data: unknown }) => void;
  onSelectNationalIncident?: (detail: NationalIncidentMarkerDetail) => void;
}

export const MapOverlayLayers: React.FC<MapOverlayLayersProps> = ({
  layers,
  hasSelectedIncident = false,
  activeIncident,
  floodPolygons,
  affectedAreas = [],
  floodPathCoordinates,
  roads,
  routes,
  bridges,
  settlements,
  teams,
  assets,
  nationalIncidents = [],
  nationalPolygons = [],
  aoiDraftPoints = [],
  onSelectItem,
  onSelectNationalIncident,
}) => {
  const activeStateName = (activeIncident?.state || '').toLowerCase();

  return (
    <>
      {/* TERRAIN SUMMITS, STRATEGIC HIGH-GROUND RIDGES & DRAINAGE GORGES */}
      {hasSelectedIncident &&
        layers.elevationContours &&
        TERRAIN_LANDMARKS.map((landmark, idx) => (
          <Marker
            key={`terrain-${idx}`}
            position={landmark.coordinates}
            icon={createTerrainIcon(landmark)}
          >
            <Tooltip direction="top" offset={[0, -10]} opacity={0.96}>
              <div className="font-mono text-xs p-1 max-w-[210px]">
                <div className="flex items-center justify-between pb-1 border-b border-slate-700 font-bold">
                  <span className="text-white">{landmark.name}</span>
                  <span className="text-emerald-400 font-extrabold">{landmark.elevation_m}m</span>
                </div>
                <div className="text-[10px] text-slate-300 mt-1">{landmark.description}</div>
                <div className="text-[9px] text-amber-300 font-semibold mt-1 bg-amber-950/70 p-1 rounded border border-amber-800/80">
                  {landmark.hazard_or_refuge}
                </div>
              </div>
            </Tooltip>
          </Marker>
        ))}

      {/* VECTOR STATE BOUNDARIES & ACTIVE DISTRICT OUTLINE (only when studying a selected incident) */}
      {hasSelectedIncident && layers.stateBoundaries && activeIncident && (
        <>
          <GeoJSON
            key={`india-states-${String(activeIncident.id)}`}
            data={{
              type: 'FeatureCollection',
              features: INDIA_STATE_BOUNDARIES_GEOJSON.features.filter(
                (f) => activeStateName && f.properties.name.toLowerCase() === activeStateName
              ),
            } as unknown as GeoJSON.GeoJsonObject}
            interactive={false}
            style={{
              color: '#06b6d4',
              weight: 2,
              dashArray: '5, 5',
              fillColor: '#0891b2',
              fillOpacity: 0.06,
              interactive: false,
            }}
          />

          {OPERATIONAL_DISTRICTS.filter((dist) => {
            const distKeyword = dist.name.split(' ')[0].toLowerCase();
            return (activeIncident.district || '').toLowerCase().includes(distKeyword);
          }).map((dist) => (
            <Polygon
              key={`dist-${dist.name}`}
              positions={dist.coordinates.map(([lon, lat]) => [lat, lon] as [number, number])}
              interactive={false}
              pathOptions={{
                color: '#f59e0b',
                weight: 2,
                dashArray: '6, 6',
                fillColor: '#d97706',
                fillOpacity: 0.07,
              }}
            />
          ))}
        </>
      )}

      {/* SELECTED INCIDENT POLYGONS (Satellite Footprints / Incident AOIs) */}
      {hasSelectedIncident &&
        nationalPolygons.map((poly) => {
          if (poly.layerKey === 'satellite_footprints' && !layers.satellite) return null;
          if (poly.layerKey === 'admin_boundaries' && !layers.stateBoundaries) return null;
          if (poly.layerKey === 'flood_risk' && !layers.floodExtent) return null;
          return (
            <Polygon
              key={poly.id}
              positions={poly.positions}
              interactive={false}
              pathOptions={{
                color: poly.layerKey === 'satellite_footprints' ? '#818cf8' : '#38bdf8',
                weight: 1.5,
                dashArray: '4, 4',
                fillOpacity: 0.06,
              }}
            />
          );
        })}

      {/* HAZARD-SPECIFIC AFFECTED AREA FOOTPRINTS & GIS ANNOTATIONS */}
      {hasSelectedIncident && layers.floodExtent && (
        <AffectedAreaLayers
          affectedAreas={affectedAreas}
          onSelectItem={onSelectItem}
        />
      )}

      {/* OPERATIONAL SATELLITE FLOOD EXTENT & SEVERITY POLYGONS */}
      {hasSelectedIncident &&
        layers.floodExtent &&
        floodPolygons.map((poly) => {
          const ring = poly.geometry_geojson.coordinates?.[0];
          if (!ring || ring.length < 3) return null;
          const coords = ring.map(([lon, lat]) => [lat, lon] as [number, number]);
          let fillColor = '#0369a1';
          const strokeColor = '#e2e8f0';
          if (poly.severity === 'critical') {
            fillColor = '#8b1a1a';
          } else if (poly.severity === 'high') {
            fillColor = '#9a3412';
          } else if (poly.severity === 'medium') {
            fillColor = '#a16207';
          }

          return (
            <Polygon
              key={poly.id}
              positions={coords}
              pathOptions={{
                color: strokeColor,
                fillColor,
                fillOpacity: layers.floodSeverity ? 0.44 : 0.32,
                weight: 1.4,
                opacity: 0.88,
                lineJoin: 'round',
              }}
              eventHandlers={{
                click: () => onSelectItem({ type: 'polygon', data: poly }),
              }}
            >
              <Tooltip direction="top" opacity={0.9} sticky>
                <div className="text-xs font-mono">
                  <span className="font-bold uppercase text-red-400">Flood Inundation Zone</span>
                  <br />
                  Severity: {poly.severity.toUpperCase()}
                  <br />
                  Depth Est: {poly.depth_estimate_m}m
                </div>
              </Tooltip>
            </Polygon>
          );
        })}

      {/* AOI Draft Polygon / Line Preview */}
      {aoiDraftPoints.length >= 2 && (
        <Polygon
          positions={aoiDraftPoints}
          interactive={false}
          pathOptions={{
            color: '#06b6d4',
            fillColor: '#0891b2',
            fillOpacity: 0.25,
            weight: 2,
            dashArray: '5, 5',
          }}
        />
      )}

      {/* Downstream Flood Path (DEM gradient simulation) */}
      {hasSelectedIncident &&
        layers.floodPath &&
        floodPathCoordinates &&
        floodPathCoordinates.length > 0 && (
        <Polyline
          positions={floodPathCoordinates.map(([lon, lat]) => [lat, lon] as [number, number])}
          pathOptions={{
            color: '#eab308',
            weight: 5,
            opacity: 0.85,
            dashArray: '8, 8',
          }}
        >
          <Tooltip direction="top" opacity={0.9}>
            <span className="font-mono text-xs font-bold text-yellow-400">
              Copernicus 30m DEM Downstream Surge Corridor
            </span>
          </Tooltip>
        </Polyline>
      )}

      {/* Road Segments */}
      {hasSelectedIncident &&
        layers.roads &&
        roads.map((r) => {
          const isBlocked = r.is_blocked;
          if (!layers.blockedRoads && isBlocked) return null;
          const positions = r.geometry_geojson.coordinates.map(
            ([lon, lat]) => [lat, lon] as [number, number]
          );

          return (
            <Polyline
              key={r.id}
              positions={positions}
              pathOptions={{
                color: isBlocked ? '#ef4444' : '#0284c7',
                weight: isBlocked ? 4 : 2.5,
                dashArray: isBlocked ? '6, 6' : undefined,
                opacity: isBlocked ? 0.95 : 0.6,
              }}
              eventHandlers={{
                click: () => onSelectItem({ type: 'road', data: r }),
              }}
            >
              <Tooltip direction="top">
                <div className="text-xs font-mono">
                  <span className="font-bold">{r.name}</span>
                  <br />
                  Status:{' '}
                  <span className={isBlocked ? 'text-red-400 font-bold' : 'text-emerald-400'}>
                    {r.status.toUpperCase()}
                  </span>
                  {r.blockage_reason && (
                    <>
                      <br />
                      Reason: {r.blockage_reason}
                    </>
                  )}
                </div>
              </Tooltip>
            </Polyline>
          );
        })}

      {/* Rescue Routes (Primary & Alternate) */}
      {hasSelectedIncident &&
        routes.map((rt) => {
        if (!layers.routes && !rt.is_alternate) return null;
        if (!layers.alternateRoutes && rt.is_alternate) return null;

        const positions = rt.waypoints_geojson.coordinates.map(
          ([lon, lat]) => [lat, lon] as [number, number]
        );
        return (
          <Polyline
            key={rt.id}
            positions={positions}
            pathOptions={{
              color: rt.is_compromised ? '#ef4444' : rt.is_alternate ? '#10b981' : '#38bdf8',
              weight: 5,
              opacity: 0.9,
              dashArray: rt.is_alternate ? '8, 6' : rt.is_compromised ? '4, 4' : undefined,
            }}
            eventHandlers={{
              click: () => onSelectItem({ type: 'route', data: rt }),
            }}
          >
            <Tooltip direction="top">
              <div className="text-xs font-mono">
                <span className="font-bold">{rt.dest_name}</span>
                <br />
                Vector: {rt.is_alternate ? 'ALTERNATE EVACUATION' : 'PRIMARY ROUTE'}
                <br />
                ETA: {rt.eta_minutes} mins ({rt.distance_km} km)
                <br />
                Safety Score: {rt.safety_score}%
              </div>
            </Tooltip>
          </Polyline>
        );
      })}

      {/* River Bridges */}
      {hasSelectedIncident &&
        layers.bridges &&
        bridges.map((b) => {
          const isCrit = b.status === 'destroyed' || b.status === 'critical';
          const icon = createCustomIcon(
            isCrit ? '#ef4444' : '#10b981',
            isCrit ? '#f87171' : '#34d399',
            'B',
            isCrit
          );

          return (
            <Marker
              key={b.id}
              position={[b.latitude, b.longitude]}
              icon={icon}
              eventHandlers={{
                click: () => onSelectItem({ type: 'bridge', data: b }),
              }}
            >
              <Popup className="tactical-popup">
                <div className="text-xs p-1">
                  <h4 className="font-bold font-mono text-slate-100">{b.name}</h4>
                  <p className="text-[11px] text-slate-300">Connecting: {b.road_name}</p>
                  <p className="font-mono text-[11px] mt-1">
                    Status:{' '}
                    <span className={isCrit ? 'text-red-400 font-bold' : 'text-emerald-400'}>
                      {b.status.toUpperCase()}
                    </span>
                  </p>
                </div>
              </Popup>
            </Marker>
          );
        })}

      {/* Monitored Settlements & Villages */}
      {hasSelectedIncident &&
        layers.settlements &&
        settlements.map((s) => {
          if (layers.isolatedOnly && !s.is_isolated) return null;
          const icon = createCustomIcon(
            s.is_isolated ? '#dc2626' : '#059669',
            s.is_isolated ? '#fca5a5' : '#6ee7b7',
            s.name?.[0] || 'S',
            s.is_isolated
          );

          return (
            <Marker
              key={s.id}
              position={[s.latitude, s.longitude]}
              icon={icon}
              eventHandlers={{
                click: () => onSelectItem({ type: 'settlement', data: s }),
              }}
            >
              <Tooltip direction="top" opacity={0.95} offset={[0, -10]}>
                <div className="text-xs font-mono">
                  <span className="font-bold text-slate-100">{s.name}</span>
                  <br />
                  Pop: ~{s.estimated_population.toLocaleString()}
                  <br />
                  Status:{' '}
                  <span className={s.is_isolated ? 'text-red-400 font-bold' : 'text-emerald-400'}>
                    {s.is_isolated ? 'ISOLATED' : 'ACCESSIBLE'}
                  </span>
                  {s.priority_score !== undefined && (
                    <>
                      <br />
                      Priority: {s.priority_score.toFixed(1)} ({s.priority_level || 'N/A'})
                    </>
                  )}
                </div>
              </Tooltip>
            </Marker>
          );
        })}

      {/* Rescue Teams */}
      {hasSelectedIncident &&
        layers.rescueTeams &&
        teams.map((t) => {
          const icon = createCustomIcon('#8b5cf6', '#c084fc', 'SAR', true);
          return (
            <Marker
              key={t.id}
              position={[t.current_lat, t.current_lon]}
              icon={icon}
              eventHandlers={{
                click: () => onSelectItem({ type: 'rescue_team', data: t }),
              }}
            >
              <Tooltip direction="top">
                <div className="text-xs font-mono">
                  <span className="font-bold">{t.name}</span>
                  <br />
                  Type: {t.team_type}
                  <br />
                  Status: {t.status.toUpperCase()}
                </div>
              </Tooltip>
            </Marker>
          );
        })}

      {/* Hospitals & Medical Triage */}
      {hasSelectedIncident &&
        layers.hospitals &&
        assets
          .filter((a) => a.asset_type === 'hospital')
          .map((h) => {
            const icon = createCustomIcon('#0d9488', '#2dd4bf', '+');
            return (
              <Marker
                key={`hospital-${h.id}`}
                position={[h.latitude, h.longitude]}
                icon={icon}
                eventHandlers={{
                  click: () => onSelectItem({ type: 'hospital', data: h }),
                }}
              >
                <Tooltip direction="top">
                  <div className="text-xs font-mono">
                    <span className="font-bold text-teal-400">{h.name}</span>
                    <br />
                    Trauma Level: District Emergency
                  </div>
                </Tooltip>
              </Marker>
            );
          })}

      {/* Evacuation Shelters & Relief Camps */}
      {hasSelectedIncident &&
        layers.shelters &&
        assets
          .filter((a) => a.asset_type === 'shelter')
          .map((s) => {
            const icon = createCustomIcon('#059669', '#34d399', '⛺');
            return (
              <Marker
                key={`shelter-${s.id}`}
                position={[s.latitude, s.longitude]}
                icon={icon}
                eventHandlers={{
                  click: () => onSelectItem({ type: 'shelter', data: s }),
                }}
              >
                <Tooltip direction="top">
                  <div className="text-xs font-mono">
                    <span className="font-bold text-emerald-400">{s.name}</span>
                    <br />
                    Type: Relief Shelter &amp; Camp
                    <br />
                    Status:{' '}
                    <span className="text-emerald-400 font-bold">{s.status.toUpperCase()}</span>
                  </div>
                </Tooltip>
              </Marker>
            );
          })}

      {/* Exposed Buildings & Infrastructure */}
      {hasSelectedIncident &&
        layers.buildings &&
        assets
          .filter((a) => a.asset_type === 'building' || a.asset_type === 'infrastructure')
          .map((b) => {
            const isDestroyed = b.status === 'destroyed';
            const isAffected = b.status === 'affected';
            const color = isDestroyed ? '#ef4444' : isAffected ? '#f59e0b' : '#38bdf8';
            const borderColor = isDestroyed ? '#fca5a5' : isAffected ? '#fcd34d' : '#7dd3fc';
            const icon = createCustomIcon(color, borderColor, '🏛️');
            return (
              <Marker
                key={`building-${b.id}`}
                position={[b.latitude, b.longitude]}
                icon={icon}
                eventHandlers={{
                  click: () => onSelectItem({ type: 'building', data: b }),
                }}
              >
                <Tooltip direction="top">
                  <div className="text-xs font-mono">
                    <span className="font-bold text-slate-200">{b.name}</span>
                    <br />
                    Status:{' '}
                    <span
                      className={
                        isDestroyed
                          ? 'text-red-400 font-bold'
                          : isAffected
                          ? 'text-amber-400 font-bold'
                          : 'text-cyan-400'
                      }
                    >
                      {b.status.toUpperCase()}
                    </span>
                    <br />
                    Damage Prob: {(b.damage_probability * 100).toFixed(0)}%
                  </div>
                </Tooltip>
              </Marker>
            );
          })}

      {/* National Command Center Incident Markers */}
      {nationalIncidents.map((inc) => (
        <Marker
          key={`cc-inc-${inc.id}`}
          position={[inc.coordinates[1], inc.coordinates[0]]}
          icon={createIncidentMarkerIcon(inc.severity, inc.hazard_type)}
          eventHandlers={{
            click: () => onSelectNationalIncident?.(inc),
          }}
        >
          <Tooltip direction="top" offset={[0, -10]}>
            <div className="text-xs font-mono">
              <div className="font-bold text-cyan-300">{inc.name}</div>
              <div className="text-[10px] text-slate-300">
                {inc.hazard_type.toUpperCase()} · {inc.severity.toUpperCase()} · {inc.location}
              </div>
            </div>
          </Tooltip>
        </Marker>
      ))}
    </>
  );
};
