import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ResourceManagementPage } from '../pages/ResourceManagementPage';
import { ReportsPage } from '../pages/ReportsPage';
import { NationalKpiStrip } from '../components/command-center/NationalKpiStrip';
import { CommandPalette } from '../components/CommandPalette';
import type { NationalOverviewResponse } from '../types/relief360';

const MOCK_INCIDENT = {
  id: 'inc_redesign_1',
  name: 'Assam Redesign Test',
  hazard_type: 'flood',
  mode: 'demo',
  status: 'active',
  is_demo: true,
  data_role: 'demo',
};

vi.mock('../context/IncidentContext', () => ({
  useIncident: () => ({
    activeIncident: MOCK_INCIDENT,
    incidents: [MOCK_INCIDENT],
    selectIncident: vi.fn(),
    copilotOpen: false,
    setCopilotOpen: vi.fn(),
  }),
}));

vi.mock('../context/ThemeContext', () => ({
  useTheme: () => ({
    theme: 'dark',
    resolvedTheme: 'dark',
    setTheme: vi.fn(),
    toggleTheme: vi.fn(),
  }),
}));

describe('Redesigned Task-Based RELIEF360 Modules', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('caps Command Center NationalKpiStrip at 4 initial cards with expand option', () => {
    const overview: NationalOverviewResponse = {
      last_updated: '2026-12-18T08:00:00Z',
      data_scope: {
        total_incidents: 1,
        active_count: 1,
        demo_count: 1,
        historical_count: 0,
        has_demo_data: true,
        include_demo: true,
      },
      kpis: [
        'active_disasters',
        'critical_alerts',
        'active_rescue_teams',
        'people_affected',
        'operational_hospitals',
        'active_relief_shelters',
      ].map((id, i) => ({
        id,
        label: `Metric ${i + 1}`,
        value: i,
        display_value: String(i),
        description: `Desc ${i + 1}`,
        trend_direction: 'neutral',
        severity: 'normal',
        status: 'available',
        is_demo: false,
        breakdown: {},
      })),
      severity_breakdown: {},
      last_satellite_observation: { available: false, is_demo: false, notice: 'None' },
    };

    render(<NationalKpiStrip overview={overview} loading={false} error={null} maxCards={4} />);

    expect(screen.getByText('Metric 1')).toBeInTheDocument();
    expect(screen.getByText('Metric 4')).toBeInTheDocument();
    expect(screen.queryByText('Metric 5')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /\+2 more metrics/i }));
    expect(screen.getByText('Metric 5')).toBeInTheDocument();
    expect(screen.getByText('Metric 6')).toBeInTheDocument();
  });

  it('renders dedicated Resource Management availability, shortages, and team roster', async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/resources/recommendations')) {
        return new Response(
          JSON.stringify({
            advisory_label: 'DECISION SUPPORT ONLY — Review required',
            recommendations: [
              {
                settlement_id: 's1',
                priority_rank: 1,
                settlement_name: 'Mayong Char',
                suggested_resources: ['Rescue Boats x2'],
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/resources')) {
        return new Response(
          JSON.stringify([
            {
              id: 'r1',
              resource_type: 'Inflatable Rescue Boats',
              unit: 'boats',
              available_quantity: 5,
              allocated_quantity: 2,
              remaining_quantity: 3,
              location_name: 'Morigaon Depot',
            },
            {
              id: 'r2',
              resource_type: 'Medical Trauma Kits',
              unit: 'kits',
              available_quantity: 4,
              allocated_quantity: 4,
              remaining_quantity: 0,
              location_name: 'Guwahati Forward Base',
            },
          ]),
          { status: 200 }
        );
      }
      if (url.includes('/teams')) {
        return new Response(
          JSON.stringify([
            { id: 't1', name: 'NDRF Squad 1', team_type: 'Boat Rescue', status: 'available' },
          ]),
          { status: 200 }
        );
      }
      if (url.includes('/priorities')) {
        return new Response(
          JSON.stringify([{ settlement_id: 's1', rank: 1, settlement_name: 'Mayong Char' }]),
          { status: 200 }
        );
      }
      return new Response('[]', { status: 200 });
    }) as typeof fetch;

    render(
      <MemoryRouter>
        <ResourceManagementPage />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByText('Inflatable Rescue Boats')).toBeInTheDocument()
    );
    expect(screen.getByText('Medical Trauma Kits')).toBeInTheDocument();
    expect(screen.getByText('Shortage')).toBeInTheDocument();
    expect(screen.getByText('NDRF Squad 1')).toBeInTheDocument();
    expect(screen.getByText('Rescue Boats x2')).toBeInTheDocument();
  });

  it('renders structured executive sections in ReportsPage instead of dumping raw JSON by default', async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).includes('/reports')) {
        return new Response(
          JSON.stringify([
            {
              id: 'rep_1',
              title: 'Brahmaputra Executive Brief',
              report_status: 'draft',
              report_kind: 'demo',
              generated_at: '2026-12-18T08:00:00Z',
              is_demo: true,
              content_json: {
                summary: {
                  isolated_settlements: 2,
                  active_missions: 3,
                },
                operational_resource_gaps: ['Deploy 2 extra boats to Raja Mayong'],
              },
            },
          ]),
          { status: 200 }
        );
      }
      return new Response('[]', { status: 200 });
    }) as typeof fetch;

    render(
      <MemoryRouter>
        <ReportsPage />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Brahmaputra Executive Brief' })).toBeInTheDocument()
    );
    expect(screen.getByText('Operational Summary')).toBeInTheDocument();
    expect(screen.getByText('Deploy 2 extra boats to Raja Mayong')).toBeInTheDocument();
  });

  it('filters workspaces and incidents inside CommandPalette and handles Escape', () => {
    const onClose = vi.fn();
    render(
      <MemoryRouter>
        <CommandPalette open onClose={onClose} />
      </MemoryRouter>
    );

    const search = screen.getByPlaceholderText(/Jump to workspace/i);
    fireEvent.change(search, { target: { value: 'Resources' } });
    expect(screen.getByText('Resources & Teams')).toBeInTheDocument();

    fireEvent.keyDown(search, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
