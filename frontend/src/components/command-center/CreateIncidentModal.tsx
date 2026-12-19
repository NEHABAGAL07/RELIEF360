import React, { useEffect, useId, useRef, useState } from 'react';
import { X } from 'lucide-react';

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
  const titleId = useId();
  const nameId = useId();
  const hazardId = useId();
  const stateId = useId();
  const districtId = useId();
  const latId = useId();
  const lonId = useId();

  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const pointerDownOutsideRef = useRef(false);

  const [newName, setNewName] = useState('');
  const [newHazard, setNewHazard] = useState('flood');
  const [newState, setNewState] = useState('Assam');
  const [newDistrict, setNewDistrict] = useState('');
  const [newLat, setNewLat] = useState('26.20');
  const [newLon, setNewLon] = useState('92.12');
  const [submitting, setSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open) {
      if (!dialog.open) {
        if (typeof dialog.showModal === 'function') {
          dialog.showModal();
        } else {
          dialog.setAttribute('open', '');
        }
      }
    } else if (dialog.open) {
      if (typeof dialog.close === 'function') {
        dialog.close();
      } else {
        dialog.removeAttribute('open');
      }
    }
  }, [open]);

  if (!open) return null;

  const isOutsideDialog = (e: React.PointerEvent<HTMLDialogElement>, dialog: HTMLDialogElement) => {
    const rect = dialog.getBoundingClientRect();
    return (
      e.clientX < rect.left ||
      e.clientX > rect.right ||
      e.clientY < rect.top ||
      e.clientY > rect.bottom
    );
  };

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
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!submitting) onClose();
      }}
      onPointerDown={(e) => {
        const dialog = dialogRef.current;
        if (dialog) pointerDownOutsideRef.current = isOutsideDialog(e, dialog);
      }}
      onPointerUp={(e) => {
        const dialog = dialogRef.current;
        if (dialog && pointerDownOutsideRef.current && isOutsideDialog(e, dialog) && !submitting) {
          onClose();
        }
        pointerDownOutsideRef.current = false;
      }}
      className="r360-dialog w-full"
    >
      <form
        onSubmit={handleCreateIncident}
        className="r360-panel r360-modal-enter r360-scroll-contain max-h-[90dvh] w-full overflow-y-auto rounded-xl p-5 text-xs shadow-2xl space-y-3.5"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
          <h1 id={titleId} className="text-sm font-semibold text-[var(--text-primary)]">
            Create Operational Incident
          </h1>
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            aria-label="Close create incident modal"
            className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {createError && (
          <div role="alert" className="r360-badge-critical rounded-md p-2.5">
            {createError}
          </div>
        )}

        <div>
          <label htmlFor={nameId} className="mb-1 block font-medium text-[var(--text-secondary)]">
            Incident Name
          </label>
          <input
            id={nameId}
            autoFocus
            required
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g., Kaziranga Flood Event"
            className="r360-input w-full rounded-md px-2.5 py-1.5"
          />
        </div>

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <div>
            <label htmlFor={hazardId} className="mb-1 block font-medium text-[var(--text-secondary)]">
              Hazard Type
            </label>
            <select
              id={hazardId}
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
            <label htmlFor={stateId} className="mb-1 block font-medium text-[var(--text-secondary)]">
              State
            </label>
            <input
              id={stateId}
              value={newState}
              onChange={(e) => setNewState(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          <div>
            <label
              htmlFor={districtId}
              className="mb-1 block font-medium text-[var(--text-secondary)]"
            >
              District
            </label>
            <input
              id={districtId}
              value={newDistrict}
              onChange={(e) => setNewDistrict(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5"
            />
          </div>
          <div>
            <label htmlFor={latId} className="mb-1 block font-medium text-[var(--text-secondary)]">
              Latitude
            </label>
            <input
              id={latId}
              type="number"
              step="any"
              value={newLat}
              onChange={(e) => setNewLat(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5 font-mono-data"
            />
          </div>
          <div>
            <label htmlFor={lonId} className="mb-1 block font-medium text-[var(--text-secondary)]">
              Longitude
            </label>
            <input
              id={lonId}
              type="number"
              step="any"
              value={newLon}
              onChange={(e) => setNewLon(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5 font-mono-data"
            />
          </div>
        </div>

        <div className="flex justify-end gap-2 border-t border-[var(--border-subtle)] pt-3">
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="r360-btn-primary rounded-md px-4 py-1.5 font-medium disabled:opacity-50"
          >
            {submitting ? 'Creating...' : 'Create Incident'}
          </button>
        </div>
      </form>
    </dialog>
  );
};
