import type {
  CommandCenterMapLayersResponse,
  CriticalIntelligenceResponse,
  HealthResponse,
  Incident,
  IncidentSummaryStats,
  KpiCard,
  NationalIncidentMarkerDetail,
  NationalOverviewResponse,
  OperationsStatusResponse,
} from '../types/relief360';

export type OperationalLevel = 'critical' | 'elevated' | 'normal' | 'unknown';

export type ResponseStatusCode = 'CRITICAL' | 'ELEVATED' | 'NORMAL' | 'UNKNOWN';

export interface DerivedOperationalStatus {
  level: OperationalLevel;
  statusText: ResponseStatusCode;
  label: string;
  detail: string;
  dotClass: string;
  badgeClass: string;
}

const RESOLVED_INCIDENT_STATUSES = new Set(['archived', 'resolved', 'closed']);

/**
 * Derive operational response status from verified backend health, incident
 * severities, and alert signals. Never fabricates NORMAL when data is missing.
 */
export function deriveOperationalStatus(params: {
  health?: HealthResponse | null;
  overview?: NationalOverviewResponse | null;
  intelligence?: CriticalIntelligenceResponse | null;
  incidents?: Incident[];
  loading?: boolean;
  error?: string | null;
}): DerivedOperationalStatus {
  const { health, overview, intelligence, incidents = [], loading = false, error = null } = params;

  const hasOverview = Boolean(overview);
  const dbHealthy = Boolean(health?.database?.connected);

  if (health && !health.database?.connected && !hasOverview) {
    return {
      level: 'unknown',
      statusText: 'UNKNOWN',
      label: 'Response Status: UNKNOWN',
      detail: health.database?.error || 'Database unavailable — response status cannot be verified',
      dotClass: 'bg-[#A5AAA6]',
      badgeClass:
        'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-muted)]',
    };
  }

  if (error && !hasOverview && incidents.length === 0) {
    return {
      level: 'unknown',
      statusText: 'UNKNOWN',
      label: 'Response Status: UNKNOWN',
      detail: error,
      dotClass: 'bg-[#A5AAA6]',
      badgeClass:
        'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-muted)]',
    };
  }

  if ((loading || (!dbHealthy && !hasOverview)) && !hasOverview && incidents.length === 0) {
    return {
      level: 'unknown',
      statusText: 'UNKNOWN',
      label: 'Response Status: UNKNOWN',
      detail: loading
        ? 'Checking operational incident and alert data'
        : 'Operational incident data unavailable',
      dotClass: 'bg-[#A5AAA6]',
      badgeClass:
        'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-muted)]',
    };
  }

  const activeIncidents = incidents.filter(
    (inc) => !RESOLVED_INCIDENT_STATUSES.has((inc.status || '').toLowerCase())
  );
  const breakdown = overview?.severity_breakdown;

  const criticalCount =
    breakdown?.critical !== undefined
      ? breakdown.critical
      : activeIncidents.filter((i) => (i.severity || '').toLowerCase() === 'critical').length;

  const criticalIntelCount = (intelligence?.items || []).filter(
    (item) => (item.severity || '').toLowerCase() === 'critical'
  ).length;

  if (criticalCount > 0 || criticalIntelCount > 0) {
    const parts: string[] = [];
    if (criticalCount > 0) parts.push(`${criticalCount} active critical incident(s)`);
    if (criticalIntelCount > 0) parts.push(`${criticalIntelCount} critical alert signal(s)`);
    return {
      level: 'critical',
      statusText: 'CRITICAL',
      label: 'Response Status: CRITICAL',
      detail: `${parts.join(' and ')} requiring immediate response`,
      dotClass: 'bg-[#EF4444]',
      badgeClass:
        'border border-[#8F252D]/45 bg-[#8F252D]/15 text-[#8F252D] dark:border-[#EF4444]/40 dark:bg-[#8F252D]/20 dark:text-[#FCA5A5]',
    };
  }

  const highCount =
    breakdown?.high !== undefined
      ? breakdown.high
      : activeIncidents.filter((i) => (i.severity || '').toLowerCase() === 'high').length;
  const moderateCount =
    breakdown?.moderate !== undefined
      ? breakdown.moderate
      : activeIncidents.filter((i) => (i.severity || '').toLowerCase() === 'moderate').length;

  const alertKpiValue =
    overview?.kpis.find((k) => k.id === 'critical_alerts')?.value ?? 0;
  const elevatedIntelCount = (intelligence?.items || []).filter((item) => {
    const sev = (item.severity || '').toLowerCase();
    return sev === 'high' || sev === 'elevated' || sev === 'warning' || sev === 'moderate';
  }).length;

  if (highCount > 0 || moderateCount > 0 || alertKpiValue > 0 || elevatedIntelCount > 0) {
    const totalAlerts = Math.max(alertKpiValue, elevatedIntelCount);
    const detail =
      highCount + moderateCount > 0
        ? `${highCount + moderateCount} elevated-risk incident(s) active`
        : `${totalAlerts} active operational alert(s) under review`;
    return {
      level: 'elevated',
      statusText: 'ELEVATED',
      label: 'Response Status: ELEVATED',
      detail,
      dotClass: 'bg-amber-500',
      badgeClass:
        'border border-amber-500/35 bg-amber-500/10 text-amber-800 dark:border-amber-400/35 dark:bg-amber-500/15 dark:text-amber-300',
    };
  }

  return {
    level: 'normal',
    statusText: 'NORMAL',
    label: 'Response Status: NORMAL',
    detail: 'No critical emergencies requiring immediate response',
    dotClass: 'bg-emerald-500',
    badgeClass:
      'border border-emerald-500/35 bg-emerald-500/10 text-emerald-800 dark:border-emerald-500/35 dark:bg-emerald-500/15 dark:text-emerald-300',
  };
}

export function deriveDashboardKpis(params: {
  overview: NationalOverviewResponse | null;
  intelligence: CriticalIntelligenceResponse | null;
  operations: OperationsStatusResponse | null;
}): KpiCard[] {
  const { overview, intelligence, operations } = params;
  const kpiById = new Map((overview?.kpis || []).map((k) => [k.id, k]));

  const activeEmergencies = kpiById.get('active_disasters') ?? {
    id: 'active_disasters',
    label: 'Active Emergencies',
    value: overview?.data_scope?.active_count ?? null,
    display_value:
      overview?.data_scope?.active_count !== undefined
        ? String(overview.data_scope.active_count)
        : 'N/A',
    description: 'Active disaster events in current scope',
    trend_direction: 'neutral',
    severity: 'normal',
    status: overview ? 'available' : 'unavailable',
    is_demo: Boolean(overview?.data_scope?.has_demo_data),
    detail_route: '/explore',
    breakdown: {},
  };

  const criticalItems = (intelligence?.items || []).filter((item) => {
    const sev = (item.severity || '').toLowerCase();
    return (
      sev === 'critical' ||
      sev === 'high' ||
      item.category === 'high_risk_area' ||
      item.category === 'critical_district'
    );
  });
  const criticalZonesCount = intelligence
    ? criticalItems.length
    : overview
      ? (overview.severity_breakdown?.critical ?? 0) + (overview.severity_breakdown?.high ?? 0)
      : null;

  const criticalRiskZones: KpiCard = {
    id: 'critical_risk_zones',
    label: 'Critical Risk Zones',
    value: criticalZonesCount,
    display_value: criticalZonesCount !== null ? String(criticalZonesCount) : 'N/A',
    description: intelligence
      ? `${criticalItems.filter((i) => (i.severity || '').toLowerCase() === 'critical').length} critical · ${
          criticalItems.filter((i) => (i.severity || '').toLowerCase() === 'high').length
        } high-priority areas`
      : 'Priority high-risk & alert corridors',
    trend_direction: 'neutral',
    severity:
      (criticalZonesCount ?? 0) > 0
        ? criticalItems.some((i) => (i.severity || '').toLowerCase() === 'critical')
          ? 'critical'
          : 'high'
        : 'normal',
    status: criticalZonesCount !== null ? 'available' : 'unavailable',
    is_demo: Boolean(overview?.data_scope?.has_demo_data),
    detail_route: '/watch',
    breakdown: {},
  };

  const peopleAffected = kpiById.get('people_affected') ?? {
    id: 'people_affected',
    label: 'People Affected',
    value: null,
    display_value: 'N/A',
    description: 'Unavailable — requires permitted WorldPop/GPW population raster',
    trend_direction: 'unavailable',
    severity: 'unavailable',
    status: 'unavailable',
    is_demo: false,
    detail_route: '/impact',
    breakdown: {},
  };

  const activeTeams = kpiById.get('active_rescue_teams') ?? {
    id: 'active_rescue_teams',
    label: 'Active Response Teams',
    value: operations?.rescue_teams?.total_registered ?? null,
    display_value: operations
      ? String((operations.rescue_teams?.deployed ?? 0) + (operations.rescue_teams?.available ?? 0))
      : 'N/A',
    description: operations
      ? `${operations.rescue_teams?.deployed ?? 0} deployed · ${operations.rescue_teams?.available ?? 0} available`
      : 'No rescue teams registered',
    trend_direction: 'neutral',
    severity: (operations?.rescue_teams?.deployed ?? 0) > 0 ? 'normal' : 'unavailable',
    status: operations ? 'available' : 'unavailable',
    is_demo: Boolean(operations?.has_demo_data),
    detail_route: '/rescue',
    breakdown: {},
  };

  const openRequestsCount = operations?.rescue_requests
    ? (operations.rescue_requests.pending ?? 0) + (operations.rescue_requests.assigned ?? 0)
    : null;
  const highPriorityReq = operations?.rescue_requests?.high_priority ?? 0;
  const openRescueRequests: KpiCard = {
    id: 'open_rescue_requests',
    label: 'Open Rescue Requests',
    value: openRequestsCount,
    display_value: openRequestsCount !== null ? String(openRequestsCount) : 'N/A',
    description: operations?.rescue_requests
      ? `${operations.rescue_requests.pending ?? 0} pending · ${highPriorityReq} high priority`
      : 'Rescue dispatch telemetry unavailable',
    trend_direction: 'neutral',
    severity:
      highPriorityReq > 0
        ? 'critical'
        : (openRequestsCount ?? 0) > 0
          ? 'high'
          : operations
            ? 'normal'
            : 'unavailable',
    status: operations ? 'available' : 'unavailable',
    is_demo: Boolean(operations?.has_demo_data),
    detail_route: '/rescue',
    breakdown: {},
  };

  return [
    { ...activeEmergencies, label: 'Active Emergencies' },
    criticalRiskZones,
    peopleAffected,
    { ...activeTeams, label: 'Active Response Teams' },
    openRescueRequests,
  ];
}

export interface PrimaryIncidentFocus {
  id: string;
  title: string;
  location: string;
  hazardType: string;
  severity: string;
  status: string;
  detectedAt: string | null;
  affectedPopulation: number | null;
  floodAreaKm2: number | null;
  activeMissionsCount: number;
  rescueTeamsCount: number;
  recommendedAction: string;
  coordinates: [number, number] | null;
  isDemo: boolean;
}

export function selectPrimaryCriticalIncident(params: {
  activeIncident: Incident | null;
  incidents: Incident[];
  summary: IncidentSummaryStats | null;
  intelligence: CriticalIntelligenceResponse | null;
  mapLayers: CommandCenterMapLayersResponse | null;
}): PrimaryIncidentFocus | null {
  const { activeIncident, incidents, summary, intelligence, mapLayers } = params;

  const markerFeatures = mapLayers?.layers?.active_disasters?.features || [];
  const severityWeight = (sev?: string | null) => {
    switch ((sev || '').toLowerCase()) {
      case 'critical':
        return 4;
      case 'high':
        return 3;
      case 'moderate':
        return 2;
      case 'low':
        return 1;
      default:
        return 0;
    }
  };

  const sortedIncidents = [...incidents].sort(
    (a, b) => severityWeight(b.severity) - severityWeight(a.severity)
  );
  const target = activeIncident || sortedIncidents[0] || null;
  const topIntel = intelligence?.items?.find((it) =>
    target ? it.incident_id === target.id : true
  ) || intelligence?.items?.[0];

  if (!target && !topIntel) return null;

  const matchedFeature = markerFeatures.find(
    (f) => String(f.properties?.id || f.id || '') === target?.id
  );
  const props = (matchedFeature?.properties || {}) as Partial<NationalIncidentMarkerDetail> & {
    location?: string;
    reported_at?: string;
  };
  const geomCoords =
    matchedFeature?.geometry?.type === 'Point'
      ? (matchedFeature.geometry.coordinates as [number, number])
      : null;

  const location =
    props.location ||
    [target?.district, target?.state, target?.country].filter(Boolean).join(', ') ||
    topIntel?.location ||
    'Location pending verification';

  return {
    id: target?.id || topIntel?.incident_id || 'focus',
    title: target?.name || topIntel?.title || 'Active Emergency',
    location,
    hazardType: target?.hazard_type || topIntel?.disaster_type || 'hazard',
    severity: target?.severity || props.severity || topIntel?.severity || 'high',
    status: target?.status || props.status || 'active',
    detectedAt: target?.created_at || props.reported_at || topIntel?.last_updated || null,
    affectedPopulation:
      summary?.population_exposed ?? props.affected_population ?? null,
    floodAreaKm2: summary?.flood_area_km2 ?? props.flood_area_km2 ?? null,
    activeMissionsCount: summary?.active_missions ?? props.active_missions_count ?? 0,
    rescueTeamsCount: props.rescue_teams_count ?? 0,
    recommendedAction:
      topIntel?.suggested_action ||
      'Verify impact telemetry and coordinate nearest standby rescue unit.',
    coordinates:
      geomCoords ||
      (target?.centroid && target.centroid.length === 2
        ? target.centroid
        : topIntel?.coordinates || null),
    isDemo: Boolean(target?.is_demo ?? topIntel?.is_demo),
  };
}
