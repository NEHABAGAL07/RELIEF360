import React from 'react';
import { Flag, X } from 'lucide-react';

interface DispatchMissionModalProps {
  open: boolean;
  newMissionTitle: string;
  setNewMissionTitle: React.Dispatch<React.SetStateAction<string>>;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const DispatchMissionModal: React.FC<DispatchMissionModalProps> = ({
  open,
  newMissionTitle,
  setNewMissionTitle,
  onClose,
  onSubmit,
}) => {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Dispatch Rescue Mission"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
    >
      <form
        onSubmit={onSubmit}
        className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Dispatch Rescue Mission
          </h2>
          <button type="button" onClick={onClose}>
            <X className="h-4 w-4 text-[var(--text-muted)]" />
          </button>
        </div>
        <div>
          <label className="mb-1 block text-[var(--text-secondary)]">Mission Objective</label>
          <input
            required
            value={newMissionTitle}
            onChange={(e) => setNewMissionTitle(e.target.value)}
            placeholder="e.g., Evacuate stranded families at Mayong Char"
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
            Dispatch
          </button>
        </div>
      </form>
    </div>
  );
};

interface FieldConfirmationModalProps {
  open: boolean;
  reporterName: string;
  setReporterName: React.Dispatch<React.SetStateAction<string>>;
  reportType: string;
  setReportType: React.Dispatch<React.SetStateAction<string>>;
  opStatus: string;
  setOpStatus: React.Dispatch<React.SetStateAction<string>>;
  targetType: string;
  setTargetType: React.Dispatch<React.SetStateAction<string>>;
  targetId: string;
  setTargetId: React.Dispatch<React.SetStateAction<string>>;
  reportSummary: string;
  setReportSummary: React.Dispatch<React.SetStateAction<string>>;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const FieldConfirmationModal: React.FC<FieldConfirmationModalProps> = ({
  open,
  reporterName,
  setReporterName,
  reportType,
  setReportType,
  opStatus,
  setOpStatus,
  targetType,
  setTargetType,
  targetId,
  setTargetId,
  reportSummary,
  setReportSummary,
  onClose,
  onSubmit,
}) => {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Submit Field Confirmation"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
    >
      <form
        onSubmit={onSubmit}
        className="r360-panel w-full max-w-md rounded-xl p-5 text-xs shadow-2xl space-y-3"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-[var(--text-primary)]">
            <Flag className="h-4 w-4 text-[var(--accent-action)]" />
            Log Confirmed Field Report
          </h2>
          <button type="button" onClick={onClose}>
            <X className="h-4 w-4 text-[var(--text-muted)]" />
          </button>
        </div>

        <input
          required
          value={reporterName}
          onChange={(e) => setReporterName(e.target.value)}
          placeholder="Reporter / Team Callsign (e.g. NDRF Unit 2)"
          className="r360-input w-full rounded-md px-2.5 py-1.5"
        />

        <div className="grid grid-cols-2 gap-2">
          <select
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="r360-input rounded-md px-2 py-1.5"
          >
            <option value="bridge_blocked">Bridge Blocked/Destroyed</option>
            <option value="road_blocked">Road Blocked</option>
            <option value="building_damage">Building Damage</option>
            <option value="rescue_needed">Urgent Rescue Needed</option>
          </select>
          <select
            value={opStatus}
            onChange={(e) => setOpStatus(e.target.value)}
            className="r360-input rounded-md px-2 py-1.5"
          >
            <option value="blocked">Status: Blocked</option>
            <option value="destroyed">Status: Destroyed</option>
            <option value="open">Status: Reopened</option>
          </select>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <select
            value={targetType}
            onChange={(e) => setTargetType(e.target.value)}
            className="r360-input rounded-md px-2 py-1.5"
          >
            <option value="bridge">Target: Bridge</option>
            <option value="road">Target: Road Segment</option>
            <option value="building">Target: Building</option>
          </select>
          <input
            value={targetId}
            onChange={(e) => setTargetId(e.target.value)}
            placeholder="Feature ID (optional)"
            className="r360-input rounded-md px-2.5 py-1.5 font-mono-data"
          />
        </div>

        <textarea
          required
          rows={3}
          value={reportSummary}
          onChange={(e) => setReportSummary(e.target.value)}
          placeholder="Observed field condition..."
          className="r360-input w-full rounded-md px-2.5 py-1.5"
        />

        <div className="flex justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-[var(--text-secondary)]"
          >
            Cancel
          </button>
          <button type="submit" className="r360-btn-action rounded-md px-3.5 py-1.5 font-semibold">
            Confirm &amp; Reroute
          </button>
        </div>
      </form>
    </div>
  );
};
