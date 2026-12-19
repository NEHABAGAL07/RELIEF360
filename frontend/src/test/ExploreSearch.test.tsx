import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ExplorePage } from '../pages/ExplorePage';

vi.mock('../components/Relief360Map', () => ({
  Relief360Map: () => <div data-testid="mock-map" />,
}));

const MOCK_INCIDENT_CTX = {
  activeIncident: {
    id: 'inc_pune',
    name: 'Pune Demo',
    hazard_type: 'flood',
    state: 'Maharashtra',
    district: 'Pune',
    centroid: [73.8567, 18.5204] as [number, number],
  },
  refreshIncidents: vi.fn(),
  selectIncident: vi.fn(),
};

vi.mock('../context/IncidentContext', () => ({
  useIncident: () => MOCK_INCIDENT_CTX,
}));

describe('Explore Disasters Location Search UX', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('debounces queries, prevents stale responses, and displays structured disambiguation', async () => {
    let resolveFirst: (r: Response) => void = () => {};
    let firstCall = true;

    globalThis.fetch = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/incidents')) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 50 }), { status: 200 })
        );
      }
      if (url.includes('/api/saved-incidents')) {
        return Promise.resolve(new Response(JSON.stringify({ incident_ids: [] }), { status: 200 }));
      }
      if (url.includes('/api/geocoding/search')) {
        if (firstCall && url.includes('q=Wa')) {
          firstCall = false;
          return new Promise<Response>((resolve) => {
            resolveFirst = resolve;
          });
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              query: 'Wagholi',
              status: 'ok',
              ambiguous: true,
              results: [
                {
                  id: 'plc_1',
                  name: 'Wagholi',
                  display_name: 'Wagholi, Pune City Subdistrict, Pune, Maharashtra, India',
                  feature_type: 'town',
                  subdistrict: 'Pune City Subdistrict',
                  district: 'Pune',
                  state: 'Maharashtra',
                  country: 'India',
                  lat: 18.5806,
                  lon: 73.9833,
                  provider: 'nominatim',
                  attribution: 'OSM',
                  is_top_match: true,
                },
                {
                  id: 'plc_2',
                  name: 'Wagholi',
                  display_name: 'Wagholi, Morshi, Amravati, Maharashtra, India',
                  feature_type: 'village',
                  subdistrict: 'Morshi',
                  district: 'Amravati',
                  state: 'Maharashtra',
                  country: 'India',
                  lat: 21.2084,
                  lon: 77.9238,
                  provider: 'nominatim',
                  attribution: 'OSM',
                },
              ],
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response('{}', { status: 404 }));
    }) as typeof fetch;

    render(
      <MemoryRouter>
        <ExplorePage />
      </MemoryRouter>
    );

    const input = screen.getByLabelText('Place name');

    // Fire an early search (unresolved slow promise)
    fireEvent.change(input, { target: { value: 'Wa' } });
    fireEvent.submit(input.closest('form')!);

    // Newer search resolves before first slow promise completes
    fireEvent.change(input, { target: { value: 'Wagholi' } });
    await waitFor(() =>
      expect(screen.getByText(/Pune City Subdistrict · Pune · Maharashtra · India/)).toBeInTheDocument()
    );

    // Resolve stale first promise with wrong place; must NOT overwrite newer Wagholi results
    resolveFirst(
      new Response(
        JSON.stringify({
          query: 'Wa',
          status: 'ok',
          results: [
            {
              id: 'plc_stale',
              name: 'StalePlace',
              display_name: 'StalePlace, Nowhere',
              feature_type: 'village',
              lat: 20,
              lon: 75,
              provider: 'nominatim',
              attribution: 'OSM',
            },
          ],
        }),
        { status: 200 }
      )
    );

    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByText('StalePlace')).not.toBeInTheDocument();
    expect(screen.getByText('Best Match')).toBeInTheDocument();
    expect(screen.getByText(/Morshi · Amravati · Maharashtra · India/)).toBeInTheDocument();

    // Floating explorer drawer integrates seamlessly over the full-screen map and collapses cleanly
    expect(screen.getByTestId('explore-map-stage').className).toContain('absolute inset-0');
    expect(screen.getByTestId('explore-floating-drawer')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Collapse disaster explorer/i }));
    expect(screen.queryByTestId('explore-floating-drawer')).not.toBeInTheDocument();
    expect(screen.getByTestId('explore-collapsed-pill')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('explore-collapsed-pill'));
    expect(screen.getByTestId('explore-floating-drawer')).toBeInTheDocument();
  });
});
