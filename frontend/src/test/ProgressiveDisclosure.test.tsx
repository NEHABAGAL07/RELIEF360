import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { CollapsibleSection, ConfirmDialog, ModuleHeader } from '../components/ui';

describe('Progressive Disclosure UI System', () => {
  it('toggles CollapsibleSection content cleanly while keeping summary badge visible', () => {
    render(
      <CollapsibleSection
        title="Advanced Filters"
        subtitle="Filter by asset class"
        badge={<span>2 active</span>}
        defaultOpen={false}
      >
        <div>Hidden filter controls</div>
      </CollapsibleSection>
    );

    expect(screen.getByText('Advanced Filters')).toBeInTheDocument();
    expect(screen.getByText('2 active')).toBeInTheDocument();
    expect(screen.queryByText('Hidden filter controls')).not.toBeInTheDocument();

    const trigger = screen.getByRole('button', { name: /Advanced Filters/i });
    expect(trigger).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(trigger);

    expect(trigger).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('Hidden filter controls')).toBeInTheDocument();
  });

  it('requires explicit confirmation or cancellation in ConfirmDialog', () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();

    render(
      <ConfirmDialog
        open
        title="Delete Session?"
        description="Removes conversation history."
        confirmLabel="Delete Session"
        onConfirm={onConfirm}
        onCancel={onCancel}
      />
    );

    expect(screen.getByRole('dialog', { name: 'Delete Session?' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onCancel).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Delete Session' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it('renders ModuleHeader with clear title, description, badge, and actions', () => {
    render(
      <ModuleHeader
        title="Impact Assessment"
        description="Compare satellite exposure with verified field damage"
        badge={<span>LIVE</span>}
        actions={<button type="button">Recompute</button>}
      />
    );

    expect(screen.getByRole('heading', { name: 'Impact Assessment' })).toBeInTheDocument();
    expect(screen.getByText(/Compare satellite exposure/)).toBeInTheDocument();
    expect(screen.getByText('LIVE')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Recompute' })).toBeInTheDocument();
  });
});
