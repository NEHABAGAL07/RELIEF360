import React from 'react';

export const ProvenanceBadge: React.FC<{
  isDemo?: boolean;
  mode?: string;
  dataRole?: string;
  verificationStatus?: string;
}> = ({ isDemo, mode, dataRole, verificationStatus }) => {
  if (isDemo || mode === 'demo' || dataRole === 'demo') {
    return (
      <span
        className="r360-badge-warning inline-flex items-center rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider"
        title="Synthetic demo data — not live satellite or field measurements"
      >
        DEMO DATA
      </span>
    );
  }
  if (verificationStatus === 'verified') {
    return (
      <span className="r360-badge-resolved inline-flex items-center rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider">
        VERIFIED
      </span>
    );
  }
  if (mode === 'real_data') {
    return (
      <span className="r360-badge-forest inline-flex items-center rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider">
        REAL DATA
      </span>
    );
  }
  if (mode === 'computed_real') {
    return (
      <span className="r360-badge-info inline-flex items-center rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider">
        COMPUTED
      </span>
    );
  }
  if (mode === 'unavailable') {
    return (
      <span className="r360-badge-warning inline-flex items-center rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider">
        UNAVAILABLE
      </span>
    );
  }
  return (
    <span className="r360-badge-resolved inline-flex items-center rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider">
      UNVERIFIED
    </span>
  );
};

export const HazardBadge: React.FC<{ hazard: string }> = ({ hazard }) => {
  const colors: Record<string, string> = {
    flood: 'r360-badge-forest',
    flash_flood: 'r360-badge-forest',
    cyclone: 'r360-badge-warning',
    landslide: 'r360-badge-resolved',
    earthquake: 'r360-badge-critical',
    wildfire: 'r360-badge-critical',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        colors[hazard?.toLowerCase()] || 'r360-badge-resolved'
      }`}
    >
      {hazard.replace(/_/g, ' ')}
    </span>
  );
};

export const SeverityBadge: React.FC<{ severity?: string | null }> = ({ severity }) => {
  const key = (severity || 'unknown').toLowerCase();
  const styles: Record<string, string> = {
    critical: 'r360-badge-critical',
    high: 'r360-badge-warning',
    moderate: 'r360-badge-forest',
    low: 'r360-badge-info',
    info: 'r360-badge-info',
    normal: 'r360-badge-resolved',
    resolved: 'r360-badge-resolved',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        styles[key] || 'r360-badge-resolved'
      }`}
    >
      {severity || 'Unknown'}
    </span>
  );
};

export const EpistemicBadge: React.FC<{ epistemicClass: string }> = ({ epistemicClass }) => {
  const map: Record<string, { label: string; style: string }> = {
    verified_observation: {
      label: 'Verified Observation',
      style: 'r360-badge-resolved',
    },
    model_prediction: {
      label: 'Model Estimate',
      style: 'r360-badge-info',
    },
    rule_based_recommendation: {
      label: 'Rule-Based Priority',
      style: 'r360-badge-forest',
    },
    unverified_report: {
      label: 'Unverified Field Report',
      style: 'r360-badge-warning',
    },
    unavailable: {
      label: 'Unavailable',
      style: 'r360-badge-resolved',
    },
  };
  const info = map[epistemicClass] || {
    label: epistemicClass,
    style: 'r360-badge-resolved',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md px-2 py-0.5 text-[10px] font-medium ${info.style}`}
    >
      {info.label}
    </span>
  );
};

export const EmptyOrUnavailableState: React.FC<{
  title: string;
  description: string;
  tone?: 'neutral' | 'warning' | 'error';
}> = ({ title, description, tone = 'neutral' }) => {
  const border =
    tone === 'error'
      ? 'r360-badge-critical'
      : tone === 'warning'
      ? 'r360-badge-warning'
      : 'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]';
  return (
    <div className={`rounded-lg p-3 text-xs ${border}`}>
      <div className="font-semibold text-[var(--text-primary)]">{title}</div>
      <div className="mt-1 leading-relaxed text-[var(--text-secondary)]">{description}</div>
    </div>
  );
};
