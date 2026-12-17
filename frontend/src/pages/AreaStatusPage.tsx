import React from 'react';
import { useIncident } from '../context/IncidentContext';
import { Relief360Map } from '../components/Relief360Map';
import { FeatureDetailPanel } from '../components/FeatureDetailPanel';
import { ProvenanceBadge } from '../components/StatusBadges';

interface AreaStatusPageProps {
  title: string;
  phaseLabel: string;
  description: string;
  showMap?: boolean;
}

export const AreaStatusPage: React.FC<AreaStatusPageProps> = ({
  title,
  phaseLabel,
  description,
  showMap = true,
}) => {
  const { activeIncident, selectedFeature, featureLoading, clearFeature } = useIncident();

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-4 py-2.5 text-xs">
        <div className="flex items-center gap-2.5">
          <h1 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h1>
          <span className="rounded border border-sky-300 bg-sky-50 px-1.5 py-0.5 font-mono text-[10px] text-sky-700 dark:border-cyan-500/40 dark:bg-cyan-500/10 dark:text-cyan-300">
            {phaseLabel}
          </span>
          {activeIncident && (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          )}
        </div>
        <div className="text-[11px] text-[var(--text-muted)]">
          {activeIncident ? activeIncident.name : 'No active incident selected'}
        </div>
      </div>

      <div className="flex flex-1 overflow-hidden">
        <div className="w-80 shrink-0 space-y-3 overflow-y-auto border-r border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4 text-xs">
          <div className="r360-panel rounded p-3">
            <div className="font-semibold text-[var(--text-primary)]">{title}</div>
            <p className="mt-1.5 leading-relaxed text-[var(--text-secondary)]">{description}</p>
          </div>
          <div className="r360-surface rounded p-3 text-[11px] text-[var(--text-muted)]">
            Shared Incident Context:{' '}
            <span className="font-mono text-[var(--text-primary)]">
              {activeIncident ? activeIncident.id : 'None'}
            </span>
          </div>
        </div>

        {showMap && (
          <div className="relative flex-1 overflow-hidden">
            <Relief360Map heightClass="h-full" showLayerDrawerByDefault={title === 'Disaster Mapping'} />
          </div>
        )}

        {(selectedFeature || featureLoading) && (
          <div className="w-80 shrink-0 h-full">
            <FeatureDetailPanel
              feature={selectedFeature}
              loading={featureLoading}
              onClose={clearFeature}
            />
          </div>
        )}
      </div>
    </div>
  );
};
