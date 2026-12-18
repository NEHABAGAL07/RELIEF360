import React from 'react';
import { X } from 'lucide-react';

interface RegisterStockModalProps {
  open: boolean;
  newResourceType: string;
  setNewResourceType: React.Dispatch<React.SetStateAction<string>>;
  newResourceQty: string;
  setNewResourceQty: React.Dispatch<React.SetStateAction<string>>;
  newResourceLoc: string;
  setNewResourceLoc: React.Dispatch<React.SetStateAction<string>>;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const RegisterStockModal: React.FC<RegisterStockModalProps> = ({
  open,
  newResourceType,
  setNewResourceType,
  newResourceQty,
  setNewResourceQty,
  newResourceLoc,
  setNewResourceLoc,
  onClose,
  onSubmit,
}) => {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Register Resource Stock"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
    >
      <form
        onSubmit={onSubmit}
        className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Register Resource Stock
          </h2>
          <button type="button" onClick={onClose}>
            <X className="h-4 w-4 text-[var(--text-muted)]" />
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="mb-1 block text-[var(--text-secondary)]">Equipment / Supply</label>
            <input
              required
              value={newResourceType}
              onChange={(e) => setNewResourceType(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5"
            />
          </div>
          <div>
            <label className="mb-1 block text-[var(--text-secondary)]">Quantity</label>
            <input
              required
              type="number"
              min={1}
              value={newResourceQty}
              onChange={(e) => setNewResourceQty(e.target.value)}
              className="r360-input w-full rounded-md px-2.5 py-1.5 font-mono-data"
            />
          </div>
        </div>
        <div>
          <label className="mb-1 block text-[var(--text-secondary)]">Depot / Staging Base</label>
          <input
            value={newResourceLoc}
            onChange={(e) => setNewResourceLoc(e.target.value)}
            className="r360-input w-full rounded-md px-2.5 py-1.5"
          />
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)]"
          >
            Cancel
          </button>
          <button type="submit" className="r360-btn-primary rounded-md px-3.5 py-1.5 font-medium">
            Save Stock
          </button>
        </div>
      </form>
    </div>
  );
};

interface RegisterTeamModalProps {
  open: boolean;
  newTeamName: string;
  setNewTeamName: React.Dispatch<React.SetStateAction<string>>;
  newTeamType: string;
  setNewTeamType: React.Dispatch<React.SetStateAction<string>>;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const RegisterTeamModal: React.FC<RegisterTeamModalProps> = ({
  open,
  newTeamName,
  setNewTeamName,
  newTeamType,
  setNewTeamType,
  onClose,
  onSubmit,
}) => {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Register Rescue Team"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
    >
      <form
        onSubmit={onSubmit}
        className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Register Rescue Team
          </h2>
          <button type="button" onClick={onClose}>
            <X className="h-4 w-4 text-[var(--text-muted)]" />
          </button>
        </div>
        <div>
          <label className="mb-1 block text-[var(--text-secondary)]">Unit Name / Callsign</label>
          <input
            required
            value={newTeamName}
            onChange={(e) => setNewTeamName(e.target.value)}
            placeholder="e.g., NDRF Boat Unit 4"
            className="r360-input w-full rounded-md px-2.5 py-1.5"
          />
        </div>
        <div>
          <label className="mb-1 block text-[var(--text-secondary)]">Specialization</label>
          <select
            value={newTeamType}
            onChange={(e) => setNewTeamType(e.target.value)}
            className="r360-input w-full rounded-md px-2.5 py-1.5"
          >
            <option value="NDRF/SDRF">NDRF/SDRF</option>
            <option value="Medical">Medical</option>
            <option value="Boat Rescue">Boat Rescue</option>
            <option value="Engineering">Engineering</option>
          </select>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)]"
          >
            Cancel
          </button>
          <button type="submit" className="r360-btn-primary rounded-md px-3.5 py-1.5 font-medium">
            Save Team
          </button>
        </div>
      </form>
    </div>
  );
};
