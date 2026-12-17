import React from 'react';
import { X, AlertTriangle, Info, Clock, Database } from 'lucide-react';
import type { FeatureDetail } from '../types/relief360';
import { ProvenanceBadge } from './StatusBadges';

interface FeatureDetailPanelProps {
  feature: FeatureDetail | null;
  loading: boolean;
  onClose: () => void;
}

export const FeatureDetailPanel: React.FC<FeatureDetailPanelProps> = ({
  feature,
  loading,
  onClose,
}) => {
  if (!feature && !loading) return null;

  return (
    <aside
      aria-label="Feature details"
      className="flex h-full w-full flex-col border-l border-[#1c2c5c] bg-[#081126] text-xs text-slate-200"
    >
      <div className="flex items-center justify-between border-b border-[#1c2c5c] px-3 py-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <Info className="h-4 w-4 shrink-0 text-cyan-400" />
          <span className="truncate font-semibold uppercase tracking-wide text-[11px] text-slate-100">
            {loading ? 'Loading Feature...' : feature?.feature_type.replace('_', ' ')}
          </span>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close feature details"
          className="rounded p-1 text-slate-400 hover:bg-[#132542] hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {loading && (
        <div className="p-4 text-slate-400">Querying backend spatial database...</div>
      )}

      {!loading && feature && (
        <div className="flex-1 space-y-3 overflow-y-auto p-3">
          <div>
            <div className="flex flex-wrap items-center gap-1.5">
              <ProvenanceBadge isDemo={feature.is_demo} dataRole={feature.data_role} />
              <span className="font-mono text-[10px] text-slate-400">{feature.id}</span>
            </div>
            <h3 className="mt-1.5 text-sm font-semibold text-white">{feature.name}</h3>
          </div>

          <div className="rounded border border-[#1c2c5c] bg-[#0e1a38] p-2.5 space-y-1.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              Attributes (Backend Record)
            </div>
            {Object.entries(feature.properties).map(([key, val]) => (
              <div key={key} className="flex items-start justify-between gap-2 border-b border-[#1c2c5c]/60 pb-1 last:border-0 last:pb-0">
                <span className="text-slate-400">{key.replace(/_/g, ' ')}</span>
                <span className="text-right font-mono text-[11px] text-slate-100">
                  {val === null || val === undefined ? 'Unavailable' : String(val)}
                </span>
              </div>
            ))}
          </div>

          <div className="rounded border border-[#1c2c5c] bg-[#0d192d] p-2.5 space-y-1.5">
            <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <Database className="h-3 w-3 text-cyan-400" />
              Provenance &amp; Confidence
            </div>
            <div className="text-slate-300">
              <span className="text-slate-400">Source:</span> {feature.source_data}
            </div>
            {feature.confidence !== null && feature.confidence !== undefined && (
              <div className="text-slate-300">
                <span className="text-slate-400">Confidence:</span>{' '}
                <span className="font-mono">{Math.round(feature.confidence * 100)}%</span>
              </div>
            )}
            {feature.timestamp && (
              <div className="flex items-center gap-1 text-slate-400">
                <Clock className="h-3 w-3" />
                <span>{new Date(feature.timestamp).toLocaleString()}</span>
              </div>
            )}
          </div>

          {feature.limitations && (
            <div className="flex items-start gap-2 rounded border border-amber-500/30 bg-amber-950/20 p-2 text-[11px] text-amber-200">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-amber-400" />
              <span>{feature.limitations}</span>
            </div>
          )}
        </div>
      )}
    </aside>
  );
};
