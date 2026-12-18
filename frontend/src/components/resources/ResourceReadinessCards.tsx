import React from 'react';

interface ResourceReadinessCardsProps {
  totalAvailable: number;
  totalRemaining: number;
  totalAllocated: number;
  deployableTeams: number;
  teamsCount: number;
  shortageItems: Array<Record<string, any>>;
}

export const ResourceReadinessCards: React.FC<ResourceReadinessCardsProps> = ({
  totalAvailable,
  totalRemaining,
  totalAllocated,
  deployableTeams,
  teamsCount,
  shortageItems,
}) => {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div className="r360-panel rounded-xl p-4 space-y-1.5">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
          Available Stock Remaining
        </div>
        <div className="flex items-baseline justify-between">
          <span className="font-mono-data text-3xl font-semibold text-[var(--text-primary)]">
            {totalRemaining}
          </span>
          <span className="font-mono-data text-[11px] text-[var(--text-muted)]">
            {totalAllocated} allocated / {totalAvailable} total
          </span>
        </div>
        <div className="h-1.5 overflow-hidden rounded-full bg-[var(--bg-muted)]">
          <div
            className="h-full rounded-full bg-[var(--accent-primary)] transition-all duration-300"
            style={{
              width: `${totalAvailable > 0 ? Math.round((totalRemaining / totalAvailable) * 100) : 0}%`,
            }}
          />
        </div>
      </div>

      <div className="r360-panel rounded-xl p-4 space-y-1.5">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
          Rescue Unit Readiness
        </div>
        <div className="flex items-baseline justify-between">
          <span className="font-mono-data text-3xl font-semibold text-[var(--text-primary)]">
            {deployableTeams}
          </span>
          <span className="font-mono-data text-[11px] text-[var(--text-muted)]">
            of {teamsCount} registered units
          </span>
        </div>
        <p className="text-[11px] text-[var(--text-muted)]">
          Units currently available or en route
        </p>
      </div>

      <div className="r360-forest rounded-xl p-4 space-y-1.5 shadow-sm">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-[#F5F5F2]/80">
          Supply Shortages
        </div>
        <div className="flex items-baseline justify-between">
          <span
            className={`font-mono-data text-3xl font-semibold ${
              shortageItems.length > 0
                ? 'text-[#FFFFFF] underline decoration-[#8F252D] decoration-2 underline-offset-4'
                : 'text-[#FFFFFF]'
            }`}
          >
            {shortageItems.length}
          </span>
          <span className="text-[11px] text-[#F5F5F2]/80">depleted pools</span>
        </div>
        <p className="text-[11px] text-[#F5F5F2]/90">
          {shortageItems.length > 0
            ? `Depleted: ${shortageItems.map((s) => s.resource_type).join(', ')}`
            : 'No fully depleted stock lines'}
        </p>
      </div>
    </div>
  );
};
