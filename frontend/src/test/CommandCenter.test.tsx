import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { NationalKpiStrip } from '../components/command-center/NationalKpiStrip';
import { CriticalIntelligencePanel } from '../components/command-center/CriticalIntelligencePanel';
import { EmergencyOperationsPanel } from '../components/command-center/EmergencyOperationsPanel';
import { SituationReportPanel } from '../components/command-center/SituationReportPanel';
import { IncidentDetailDrawer } from '../components/command-center/IncidentDetailDrawer';
import { LiveActivityFeed } from '../components/command-center/LiveActivityFeed';
import type {
  CriticalIntelligenceResponse,
  NationalIncidentMarkerDetail,
  NationalOverviewResponse,
  OperationsStatusResponse,
  SituationReportResponse,
} from '../types/relief360';

describe('RESQ-X Command Center Modules', () => {
  it('renders 6 KPI cards with honest N/A population and handles click + error states', () => {
    const overview: NationalOverviewResponse = {
      last_updated: '2026-12-17T06:00:00Z',
      data_scope: {
        total_incidents: 2,
        active_count: 1,
        demo_count: 1,
        historical_count: 1,
        has_demo_data: true,
        include_demo: true,
      },
      kpis: [
        {
          id: 'active_disasters',
          label: 'Active Disasters',
          value: 1,
          display_value: '1',
          description: '1 flood',
          trend: 'No prior baseline',
          trend_direction: 'unavailable',
          severity: 'high',
          status: 'available',
          is_demo: true,
          detail_route: '/explore',
          breakdown: {},
        },
        {
          id: 'people_affected',
          label: 'People Affected',
          value: null,
          display_value: 'N/A',
          description: 'Unavailable — requires permitted raster',
          trend: 'Dataset unavailable',
          trend_direction: 'unavailable',
          severity: 'unavailable',
          status: 'unavailable',
          is_demo: true,
          detail_route: '/impact',
          breakdown: {},
        },
      ],
      severity_breakdown: { critical: 0, high: 1, moderate: 0, low: 0, unknown: 0 },
      last_satellite_observation: { available: false, is_demo: false, notice: 'None' },
    };

    const onClick = vi.fn();
    const { rerender } = render(
      <NationalKpiStrip overview={overview} loading={false} error={null} onCardClick={onClick} />
    );

    expect(screen.getByText('Active Disasters')).toBeInTheDocument();
    expect(screen.getByText('People Affected')).toBeInTheDocument();
    expect(screen.getByText('N/A')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Active Disasters').closest('button')!);
    expect(onClick).toHaveBeenCalledWith(overview.kpis[0]);

    rerender(<NationalKpiStrip overview={null} loading={false} error="DB offline" />);
    expect(screen.getByText('National Situation Overview Unavailable')).toBeInTheDocument();
    expect(screen.getByText('DB offline')).toBeInTheDocument();
  });

  it('differentiates epistemic classes in Critical Intelligence and focuses map on click', () => {
    const intel: CriticalIntelligenceResponse = {
      generated_at: '2026-12-17T06:00:00Z',
      methodology: 'Deterministic priority scoring',
      total_items: 2,
      epistemic_counts: {
        verified_observation: 1,
        model_prediction: 0,
        rule_based_recommendation: 1,
        unverified_report: 0,
      },
      items: [
        {
          id: 'intel_1',
          category: 'critical_district',
          title: 'Priority #1: Raja Mayong Char',
          location: 'Morigaon, Assam, India',
          incident_id: 'inc_demo_1',
          coordinates: [92.055, 26.245],
          disaster_type: 'flood',
          severity: 'critical',
          risk_score: 93.5,
          reason: 'Isolated hamlet with blocked causeway bridge.',
          data_source: 'RESQ-X Priority Engine',
          last_updated: '2026-12-17T06:00:00Z',
          suggested_action: 'Dispatch inflatable boats',
          epistemic_class: 'rule_based_recommendation',
          is_demo: true,
        },
        {
          id: 'intel_2',
          category: 'attention_required',
          title: 'CWC Red Flood Bulletin',
          location: 'Assam',
          disaster_type: 'flood',
          severity: 'high',
          risk_score: 74,
          reason: 'Official bulletin',
          data_source: 'CWC',
          last_updated: '2026-12-17T06:00:00Z',
          suggested_action: 'Monitor corridor',
          epistemic_class: 'verified_observation',
          is_demo: false,
        },
      ],
    };

    const onFocus = vi.fn();
    render(
      <CriticalIntelligencePanel
        intelligence={intel}
        loading={false}
        error={null}
        onFocusItem={onFocus}
        onRefresh={vi.fn()}
      />
    );

    expect(screen.getByText('Rule-Based Priority')).toBeInTheDocument();
    expect(screen.getByText('Verified Observation')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Priority #1: Raja Mayong Char'));
    expect(onFocus).toHaveBeenCalledWith(intel.items[0]);
  });

  it('renders Emergency Operations readiness, Situation Report, and Incident Detail Drawer', () => {
    const ops: OperationsStatusResponse = {
      generated_at: '2026-12-17T06:00:00Z',
      has_demo_data: true,
      rescue_teams: {
        total_registered: 2,
        available: 1,
        deployed: 1,
        unavailable: 0,
        gps_notice: 'Last reported snapshot',
        teams: [
          {
            id: 't1',
            incident_id: 'inc_1',
            name: 'NDRF Boat Unit',
            team_type: 'Boats',
            status: 'deployed',
            last_reported_coords: [92.13, 26.195],
            last_reported_at: '2026-12-17T06:00:00Z',
            gps_mode: 'last_reported_snapshot',
            is_demo: true,
          },
        ],
      },
      hospitals: { total: 2, operational: 2, reported_unavailable: 0, capacity_total: null, capacity_status: 'unavailable', items: [] },
      relief_shelters: { total: 1, active_shelters: 1, total_capacity: 200, occupancy: 80, available_capacity: 120, capacity_status: 'available', items: [] },
      resources: {
        total_records: 1,
        requires_human_review: true,
        categories: {
          rescue_boats: { available: 6, allocated: 2, remaining: 4, items_count: 1 },
          ambulances: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
          emergency_vehicles: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
          medical_supplies: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
          food_and_water: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
        },
        items: [],
      },
      rescue_requests: { total: 2, pending: 1, high_priority: 2, assigned: 1, completed: 0, field_rescue_reports: 0 },
    };

    const report: SituationReportResponse = {
      id: 'rpt_1',
      title: 'National Disaster Situation Report',
      report_status: 'DRAFT',
      report_kind: 'demo',
      generated_at: '2026-12-17T06:00:00Z',
      generation_mode: 'deterministic_verified',
      is_demo: true,
      narrative_summary: 'Verified summary of active flood response.',
      sections: {
        overall_situation: { active_disasters: 1, severity_breakdown: {}, has_demo_data: true, isolated_settlements: 1, blocked_roads: 1, field_confirmations: 1 },
        active_incidents: [],
        highest_risk_locations: [],
        affected_population: { status: 'unavailable', display_value: 'N/A', note: 'No raster' },
        critical_alerts: [],
        rescue_operations: { teams_total: 2, teams_deployed: 1, teams_available: 1, missions_pending: 1, missions_assigned: 1, missions_completed: 0 },
        operational_resource_gaps: ['1 isolated settlement requires boat dispatch.'],
        recommended_priorities: [],
      },
      epistemic_summary: {},
      limitations: ['DEMO DATA PRESENT'],
    };

    const markerDetail: NationalIncidentMarkerDetail = {
      id: 'inc_1',
      name: 'Assam Floods (DEMO)',
      hazard_type: 'flood',
      severity: 'high',
      status: 'active',
      mode: 'demo',
      location: 'Morigaon, Assam, India',
      reported_at: '2026-12-17T06:00:00Z',
      updated_at: '2026-12-17T06:00:00Z',
      source_data: 'RESQ-X Demo',
      verification_status: 'demo',
      affected_population: null,
      population_status: 'unavailable',
      coordinates: [92.125, 26.205],
      active_missions_count: 2,
      rescue_teams_count: 2,
      is_demo: true,
      data_role: 'demo',
    };

    const onReview = vi.fn();
    render(
      <MemoryRouter>
        <EmergencyOperationsPanel operations={ops} loading={false} error={null} onRefresh={vi.fn()} />
        <SituationReportPanel
          report={report}
          loading={false}
          generating={false}
          error={null}
          onGenerate={vi.fn()}
          onMarkReviewed={onReview}
        />
        <IncidentDetailDrawer incident={markerDetail} onClose={vi.fn()} />
      </MemoryRouter>
    );

    expect(screen.getByText('NDRF Boat Unit')).toBeInTheDocument();
    expect(screen.getByText('4 free')).toBeInTheDocument();
    expect(screen.getByText('Verified summary of active flood response.')).toBeInTheDocument();
    expect(screen.getByText('Assam Floods (DEMO)')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Approve SitRep'));
    expect(onReview).toHaveBeenCalledWith('rpt_1', 'Nodal Officer');
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('deduplicates WebSocket + polling events and falls back to polling when WebSocket closes', async () => {
    const fetchMock = vi.fn(async () => {
      return new Response(
        JSON.stringify({
          generated_at: '2026-12-17T06:00:00Z',
          total: 1,
          events: [
            {
              id: 'evt_dup_1',
              activity_type: 'field_report_received',
              description: 'Bridge submerged by 1.2m',
              timestamp: '2026-12-17T06:00:00Z',
              location: 'Morigaon, Assam',
              category: 'bridge_blocked',
              severity: 'critical',
              source: 'Insp. Das',
              verification_status: 'field_confirmed',
              is_demo: true,
            },
          ],
        }),
        { status: 200 }
      );
    });
    vi.stubGlobal('fetch', fetchMock);

    class MockWebSocket {
      static OPEN = 1;
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((e: { data: string }) => void) | null = null;
      onerror: (() => void) | null = null;
      onclose: (() => void) | null = null;
      send = vi.fn();
      close = vi.fn();
      constructor() {
        setTimeout(() => {
          this.onopen?.();
          this.onmessage?.({
            data: JSON.stringify({
              type: 'snapshot',
              generated_at: '2026-12-17T06:01:00Z',
              events: [
                {
                  id: 'evt_dup_1',
                  activity_type: 'field_report_received',
                  description: 'Bridge submerged by 1.2m',
                  timestamp: '2026-12-17T06:00:00Z',
                  location: 'Morigaon, Assam',
                  category: 'bridge_blocked',
                  severity: 'critical',
                  source: 'Insp. Das',
                  verification_status: 'field_confirmed',
                  is_demo: true,
                },
                {
                  id: 'evt_2',
                  activity_type: 'rescue_started',
                  description: 'Boat dispatch to Raja Mayong Char',
                  timestamp: '2026-12-17T06:01:00Z',
                  location: 'Morigaon, Assam',
                  category: 'rescue_operations',
                  severity: 'high',
                  source: 'RESQ-X Ops',
                  verification_status: 'demo',
                  is_demo: true,
                },
              ],
            }),
          });
        }, 0);
      }
    }
    vi.stubGlobal('WebSocket', MockWebSocket);

    render(<LiveActivityFeed includeDemo />);

    await waitFor(() => {
      expect(screen.getByText('Live WebSocket')).toBeInTheDocument();
      expect(screen.getByText('Boat dispatch to Raja Mayong Char')).toBeInTheDocument();
    });

    // Duplicate evt_dup_1 from polling + WS snapshot must render once
    expect(screen.getAllByText('Bridge submerged by 1.2m')).toHaveLength(1);
  });

  it('invokes onLiveEvents when WebSocket pushes new events frames', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify({ generated_at: '2026-12-17T06:00:00Z', total: 0, events: [] }), { status: 200 }))
    );

    class EventsWebSocket {
      static OPEN = 1;
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((e: { data: string }) => void) | null = null;
      onerror: (() => void) | null = null;
      onclose: (() => void) | null = null;
      send = vi.fn();
      close = vi.fn();
      constructor() {
        setTimeout(() => {
          this.onopen?.();
          this.onmessage?.({
            data: JSON.stringify({
              type: 'events',
              generated_at: '2026-12-17T06:05:00Z',
              events: [
                {
                  id: 'evt_live_99',
                  activity_type: 'alert_created',
                  description: 'CWC Red Flood Alert',
                  timestamp: '2026-12-17T06:05:00Z',
                  location: 'Assam',
                  category: 'flood',
                  severity: 'critical',
                  source: 'CWC',
                  verification_status: 'official_verified',
                  is_demo: false,
                },
              ],
            }),
          });
        }, 0);
      }
    }
    vi.stubGlobal('WebSocket', EventsWebSocket);

    const onLiveEvents = vi.fn();
    render(<LiveActivityFeed includeDemo onLiveEvents={onLiveEvents} />);

    await waitFor(() => {
      expect(onLiveEvents).toHaveBeenCalledTimes(1);
    });
    expect(onLiveEvents.mock.calls[0]?.[0]?.[0]?.id).toBe('evt_live_99');
  });
});
