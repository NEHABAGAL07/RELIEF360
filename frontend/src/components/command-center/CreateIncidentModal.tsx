import React, { useState } from 'react';

interface CreateIncidentModalProps {
  open: boolean;
  onClose: () => void;
  onSubmitIncident: (payload: {
    name: string;
    hazard_type: string;
    state?: string;
    district?: string;
    lat: number;
    lon: number;
  }) => Promise<void>;
}

export const CreateIncidentModal: React.FC<CreateIncidentModalProps> = ({
  open,
  onClose,
  onSubmitIncident,
}) => {
  const [newName, setNewName] = useState('');
  const [newHazard, setNewHazard] = useState('flood');
  const [newState, setNewState] = useState('Assam');
  const [newDistrict, setNewDistrict] = useState('');
  const [newLat, setNewLat] = useState('26.20');
  const [newLon, setNewLon] = useState('92.12');
  const [submitting, setSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  if (!open) return null;

  const handleCreateIncident = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setCreateError(null);
    try {
      await onSubmitIncident({
        name: newName.trim(),
        hazard_type: newHazard,
        state: newState.trim() || undefined,
        district: newDistrict.trim() || undefined,
        lat: Number(newLat),
        lon: Number(newLon),
      });
      setNewName('');
      onClose();
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : 'Failed to create incident');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Create New Incident"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-3 sm:p-4"
    >
      <form
        onSubmit={handleCreateIncident}
        className="r360-panel max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-xl p-5 text-xs shadow-2xl space-y-3"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Create Operational Incident
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            Close
          </button>
        </div>

        {createError && <div className="r360-badge-critical rounded-md p-2">{createError}</div>}

        <div>
          <label className="mb-1 block text-[var(--text-secondary)]">Incident Name</label>
          <input
            required
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g., Kaziranga Flood Event"
            className="r360-input w-full rounded-md px-2.5 py-1.5"
          />
        </div>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-[var(--text-secondary)]">Hazard Type</label>
            <select
              value={newHazard}
              onChange={(e) => setNewHazard(e.target.value)}
              className="r360-input w-full rounded-md px-2 py-1.5"
            >
              <option value="flood">Flood</option>
              <option value="cyclone">Cyclone</option>
              <option value="landslide">Landslide</option>
              <option value="earthquake">Earthquake</option>
              <option value="wildfire">Wildfire</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-[var(--text-secondary)]">State</label>
            <input
              value={newState}
              onChange={(e) => setNewState(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-[var(--text-secondary)]">District</label>
            <input
              value={newDistrict}
              onChange={(e) => setNewDistrict(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5"
            />
          </div>
          <div>
            <label className="mb-1 block text-[var(--text-secondary)]">Latitude</label>
            <input
              type="number"
              step="any"
              value={newLat}
              onChange={(e) => setNewLat(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5 font-mono-data"
            />
          </div>
          <div>
            <label className="mb-1 block text-[var(--text-secondary)]">Longitude</label>
            <input
              type="number"
              step="any"
              value={newLon}
              onChange={(e) => setNewLon(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5 font-mono-data"
            />
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="r360-btn-primary rounded-md px-3.5 py-1.5 font-medium disabled:opacity-50"
          >
            {submitting ? 'Creating...' : 'Create Incident'}
          </button>
        </div>
      </form>
    </div>
  );
};
