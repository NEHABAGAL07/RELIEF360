import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { CopilotPage } from '../pages/CopilotPage';

const mockExecuteWorkspaceAction = vi.fn();
const mockSelectIncident = vi.fn();
const mockIncidents = [
  {
    id: 'inc_assam_1',
    name: 'Assam Flood Test',
    hazard_type: 'flood',
    mode: 'demo',
    status: 'active',
    country: 'India',
    state: 'Assam',
    district: 'Morigaon',
    severity: 'critical',
    is_demo: true,
    data_role: 'demo',
    analysis_status: 'completed',
    version: 1,
    created_at: '2026-07-01T00:00:00Z',
    updated_at: '2026-07-01T00:00:00Z',
  },
];

const mockIncidentState = {
  incidents: mockIncidents,
  activeIncident: mockIncidents[0],
  selectIncident: mockSelectIncident,
  executeWorkspaceAction: mockExecuteWorkspaceAction,
};

vi.mock('../context/IncidentContext', () => ({
  useIncident: () => mockIncidentState,
}));

describe('Copilot 2.0 Operational Workspace', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders tool execution pills, workspace actions, and operator action approval flow', async () => {
    let approveCalled = false;
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes('/api/copilot/status')) {
        return new Response(
          JSON.stringify({
            provider: 'none',
            model: null,
            configured: false,
            supported_providers: ['openai', 'anthropic', 'gemini', 'ollama'],
            fallback_mode: 'grounded_deterministic',
            version: '2.0',
            tool_count: 17,
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/knowledge')) {
        return new Response(
          JSON.stringify({
            documents: [
              {
                id: 'doc_1',
                title: 'NDMA Flood SOP 2024',
                category: 'sop',
                source_organization: 'NDMA',
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/conversations')) {
        return new Response(JSON.stringify({ conversations: [] }), { status: 200 });
      }
      if (url.includes('/api/copilot/actions/act_1/approve') && init?.method === 'POST') {
        approveCalled = true;
        return new Response(
          JSON.stringify({
            id: 'act_1',
            incident_id: 'inc_assam_1',
            risk_tier: 'critical',
            action_type: 'assign_team',
            title: 'Dispatch NDRF Boat Squad 7 to Majuli Char North',
            target_location: 'Majuli Char North',
            resources_involved: ['NDRF Boat Squad 7'],
            expected_impact: 'Creates mission and sets team status to deployed.',
            warnings: ['Verify river current before launch.'],
            payload_json: {},
            requires_approval: true,
            status: 'executed',
            decided_by: 'operator',
            created_at: '2026-07-01T00:00:00Z',
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/actions')) {
        return new Response(JSON.stringify({ actions: [] }), { status: 200 });
      }
      if (url.includes('/api/copilot/monitoring')) {
        return new Response(
          JSON.stringify({
            generated_at: '2026-07-01T00:00:00Z',
            total_events: 1,
            events: [
              {
                id: 'mon_1',
                what_changed: '1 settlement(s) currently isolated',
                location: 'Morigaon, Assam',
                why_it_matters: 'Cut off from road network',
                source: 'NetworkX Connectivity Engine',
                timestamp: '2026-07-01T00:00:00Z',
                recommended_next_action: 'Deploy boat rescue',
                severity: 'critical',
              },
            ],
            provider_statuses: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/predictive-risk')) {
        return new Response(
          JSON.stringify({
            status: 'ok',
            flood_observations: 2,
            flood_expanding: true,
            blocked_road_segments: 1,
            settlement_risks: [
              {
                settlement_id: 'stl_1',
                settlement_name: 'Majuli Char North',
                risk_classification: 'critical',
                risk_score: 87.0,
                contributing_factors: ['cut off from road/hospital network'],
                confidence: 'medium',
              },
            ],
            limitations: ['Rule-based indicator only.'],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/query')) {
        return new Response(
          JSON.stringify({
            status: 'ok',
            mode: 'grounded_deterministic',
            conversation_id: 'conv_1',
            incident_id: 'inc_assam_1',
            active_settlement: {
              id: 'stl_1',
              name: 'Majuli Char North',
              isolation_status: 'isolated',
              exposure_status: 'potentially_exposed',
              coordinates: [92.36, 26.26],
            },
            is_demo: true,
            answer: 'Majuli Char North is isolated; dispatch proposal staged for approval.',
            verified_facts: ['Active Target Settlement: Majuli Char North.'],
            estimates: ['Alternate route 6.4 km available.'],
            unavailable_information: ['WorldPop raster not configured.'],
            sources: [{ type: 'database_tool', name: 'get_isolated_settlements' }],
            tool_calls: [
              {
                tool_name: 'get_isolated_settlements',
                status: 'ok',
                summary: '1 isolated',
                source: 'NetworkX',
              },
            ],
            workspace_actions: [
              {
                action_type: 'highlight_settlement',
                workspace: 'mapping',
                label: 'Focus Map on Majuli Char North',
                params: { incident_id: 'inc_assam_1', settlement_id: 'stl_1', lon: 92.36, lat: 26.26 },
              },
            ],
            proposed_actions: [
              {
                id: 'act_1',
                incident_id: 'inc_assam_1',
                risk_tier: 'critical',
                action_type: 'assign_team',
                title: 'Dispatch NDRF Boat Squad 7 to Majuli Char North',
                target_location: 'Majuli Char North',
                resources_involved: ['NDRF Boat Squad 7'],
                expected_impact: 'Creates mission and sets team status to deployed.',
                warnings: ['Verify river current before launch.'],
                payload_json: {},
                requires_approval: true,
                status: 'pending_approval',
                created_at: '2026-07-01T00:00:00Z',
              },
            ],
            llm: {
              provider: 'none',
              model: null,
              configured: false,
              supported_providers: [],
              fallback_mode: 'grounded_deterministic',
            },
          }),
          { status: 200 }
        );
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    render(
      <MemoryRouter>
        <CopilotPage />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByText('1 settlement(s) currently isolated')).toBeInTheDocument()
    );

    fireEvent.click(screen.getByText('Which settlements are isolated?'));

    await waitFor(() =>
      expect(screen.getAllByText('get_isolated_settlements').length).toBeGreaterThanOrEqual(1)
    );
    expect(screen.getByText('Active Target Settlement: Majuli Char North.')).toBeInTheDocument();

    // Test cross-workspace map focus trigger
    fireEvent.click(screen.getByText('Focus Map on Majuli Char North'));
    expect(mockExecuteWorkspaceAction).toHaveBeenCalledTimes(1);

    // Test critical action approval execution
    fireEvent.click(screen.getByText('Approve & Execute'));
    await waitFor(() => expect(approveCalled).toBe(true));
    await waitFor(() =>
      expect(screen.getByText(/Action executed \(assign_team\)/)).toBeInTheDocument()
    );
  });
});
