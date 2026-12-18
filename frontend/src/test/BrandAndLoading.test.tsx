import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { BrandLoadingScreen, ReliefLogo } from '../components/brand';
import { Curtain } from '../motion/Curtain';
import { LandingPage } from '../pages/LandingPage';

describe('RELIEF360 Custom Emblem & Orbital Loading Behavior', () => {
  it('renders sculptural R, beacon star, globe sphere, and tilted satellite orbit statically by default', () => {
    const { container, rerender } = render(<ReliefLogo size={36} />);
    expect(container.querySelectorAll('svg path').length).toBe(3); // R upper wing + R pillar + beacon star
    expect(container.querySelector('svg ellipse')).toBeInTheDocument();
    expect(container.querySelectorAll('svg circle').length).toBe(2); // globe sphere + satellite node
    expect(container.querySelector('.r360-logo-orbit')).not.toBeInTheDocument();

    rerender(<ReliefLogo size={52} spinning variant="dark" />);
    expect(container.querySelector('.r360-logo-orbit')).toBeInTheDocument();
    expect(container.querySelector('.r360-logo-breathe')).toBeInTheDocument();
  });

  it('renders centered BrandLoadingScreen only for genuine loading states', () => {
    const { rerender } = render(
      <BrandLoadingScreen
        variant="fullscreen"
        label="Synchronizing operational telemetry"
        sublabel="Loading PostGIS & map layers"
      />
    );
    expect(screen.getByRole('status')).toBeInTheDocument();
    expect(screen.getByText('Synchronizing operational telemetry')).toBeInTheDocument();
    expect(screen.getByText('Loading PostGIS & map layers')).toBeInTheDocument();

    rerender(<BrandLoadingScreen variant="inline" label="Querying Sentinel-1..." />);
    expect(screen.getByText('Querying Sentinel-1...')).toBeInTheDocument();
  });

  it('does not show a permanent or oversized logo blocker on LandingPage or Curtain transitions', () => {
    const { container } = render(
      <MemoryRouter>
        <Curtain />
        <LandingPage />
      </MemoryRouter>
    );
    expect(screen.getByRole('heading', { name: /Before the water rises/i })).toBeInTheDocument();
    expect(container.querySelector('.loader')).not.toBeInTheDocument();
    expect(container.querySelector('.r360-logo-orbit')).not.toBeInTheDocument();
  });
});
