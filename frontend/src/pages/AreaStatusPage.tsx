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
      <div className="flex items-center justify-between border-b border-[#1c2c5c] bg-[#081126] px-4 py-2.5 text-xs">
        <div className="flex items-center gap-2.5">
          <h1 className="text-sm font-semibold text-white">{title}</h1>
          <span className="rounded border border-cyan-500/40 bg-cyan-500/10 px-1.5 py-0.5 text-[10px] font-mono text-cyan-300">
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
        <div className="text-[11px] text-slate-400">
          {activeIncident ? activeIncident.name : 'No active incident selected'}
        </div>
      </div>

      <div className="flex flex-1 overflow-hidden">
        <div className="w-80 shrink-0 border-r border-[#1c2c5c] bg-[#050b1a] p-4 text-xs space-y-3 overflow-y-auto">
          <div className="rounded border border-[#1c2c5c] bg-[#0e1a38] p-3">
            <div className="font-semibold text-slate-100">{title}</div>
            <p className="mt-1.5 text-slate-300 leading-relaxed">{description}</p>
          </div>
          <div className="rounded border border-[#1c2c5c] bg-[#081126] p-3 text-[11px] text-slate-400">
            Shared Incident Context:{' '}
            <span className="font-mono text-slate-200">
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
