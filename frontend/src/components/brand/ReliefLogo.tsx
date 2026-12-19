import React, { useId } from 'react';
import { useTheme } from '../../context/ThemeContext';

export interface ReliefLogoProps {
  /** Pixel size (width & height). Defaults to 28px. */
  size?: number;
  /** Activates orbital ring & satellite node rotation ONLY during active loading. */
  spinning?: boolean;
  /** Optional explicit palette override; defaults to active app theme. */
  variant?: 'auto' | 'dark' | 'light';
  /** Subtle scale lift on hover in navigation bars. */
  interactive?: boolean;
  className?: string;
}

const R_UPPER_WING =
  'M 10.8 11.4 L 22.0 11.4 C 27.6 11.4 29.0 17.2 23.6 21.6 L 28.4 29.6 L 23.7 29.6 L 19.3 22.2 C 23.2 19.8 24.1 17.9 23.9 16.4 C 23.7 15.0 22.3 14.3 20.1 14.3 L 12.8 14.3 Z';
const R_LEFT_PILLAR = 'M 13.6 17.1 L 18.2 17.1 L 11.9 28.6 L 7.4 28.6 Z';
const BEACON_STAR =
  'M 19.6 17.1 L 20.4 19.3 L 22.6 20.1 L 20.4 20.9 L 19.6 23.1 L 18.8 20.9 L 16.6 20.1 L 18.8 19.3 Z';

/**
 * Custom RELIEF360 Brand Mark in Black / Forest Green / Deep Crimson / White.
 */
export const ReliefLogo: React.FC<ReliefLogoProps> = ({
  size = 28,
  spinning = false,
  variant = 'auto',
  interactive = false,
  className = '',
}) => {
  const uid = useId().replace(/:/g, '');
  let resolved: 'dark' | 'light' = 'dark';
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    const { resolvedTheme } = useTheme();
    resolved = variant === 'auto' ? resolvedTheme : variant;
  } catch {
    resolved = variant === 'light' ? 'light' : 'dark';
  }

  const isDark = resolved === 'dark';

  const rGradId = `r360-r-${uid}`;
  const orbitGradId = `r360-orb-${uid}`;
  const satGradId = `r360-sat-${uid}`;
  const globeGradId = `r360-globe-${uid}`;

  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center ${
        interactive ? 'transition-transform duration-150 hover:scale-[1.05]' : ''
      } ${className}`}
      style={{ width: size, height: size }}
    >
      <svg
        viewBox="0 0 40 40"
        width={size}
        height={size}
        fill="none"
        aria-hidden="true"
        className={spinning ? 'r360-logo-breathe' : ''}
      >
        <defs>
          <radialGradient id={globeGradId} cx="45%" cy="35%" r="65%">
            <stop
              offset="0%"
              stopColor={isDark ? '#6866FF' : '#F5F5F2'}
              stopOpacity={isDark ? 0.55 : 0.95}
            />
            <stop
              offset="75%"
              stopColor={isDark ? '#19182D' : '#FFFFFF'}
              stopOpacity={isDark ? 0.78 : 0.50}
            />
            <stop offset="100%" stopColor={isDark ? '#0D0C16' : '#FFFFFF'} stopOpacity="0" />
          </radialGradient>

          <linearGradient id={rGradId} x1="8" y1="10" x2="30" y2="30" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={isDark ? '#C9E8FF' : '#080909'} />
            <stop offset="60%" stopColor={isDark ? '#B8B8FF' : '#202321'} />
            <stop offset="100%" stopColor={isDark ? '#6866FF' : '#183D2B'} />
          </linearGradient>

          <linearGradient id={orbitGradId} x1="8" y1="30" x2="34" y2="8" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={isDark ? '#6866FF' : '#183D2B'} stopOpacity="0.35" />
            <stop offset="55%" stopColor={isDark ? '#C9E8FF' : '#183D2B'} stopOpacity="0.92" />
            <stop offset="100%" stopColor={isDark ? '#B9F0D7' : '#8F252D'} stopOpacity="0.80" />
          </linearGradient>

          <radialGradient id={satGradId} cx="35%" cy="35%" r="65%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="55%" stopColor={isDark ? '#6866FF' : '#8F252D'} />
            <stop offset="100%" stopColor={isDark ? '#B9F0D7' : '#183D2B'} />
          </radialGradient>
        </defs>

        {/* Earth Horizon Ring */}
        <circle
          cx="20"
          cy="19.5"
          r="13.5"
          fill={`url(#${globeGradId})`}
          stroke={isDark ? '#B8B8FF' : '#A5AAA6'}
          strokeOpacity="0.75"
          strokeWidth="0.75"
        />

        {/* Sculpted Stencil R Monogram */}
        <path d={R_UPPER_WING} fill={`url(#${rGradId})`} />
        <path d={R_LEFT_PILLAR} fill={`url(#${rGradId})`} />

        {/* Central 4-Point Beacon Star */}
        <path d={BEACON_STAR} fill={isDark ? '#B9F0D7' : '#8F252D'} />

        {/* Elliptical Orbit & Satellite Node */}
        <g
          className={spinning ? 'r360-logo-orbit' : ''}
          style={{ transformOrigin: '20px 19.5px' }}
        >
          <ellipse
            cx="20.4"
            cy="18.6"
            rx="16.2"
            ry="6.4"
            transform="rotate(-38 20.4 18.6)"
            stroke={`url(#${orbitGradId})`}
            strokeWidth="1.25"
            strokeDasharray="34 18"
            strokeLinecap="round"
          />
          <circle
            cx="31.3"
            cy="11.2"
            r="2.2"
            fill={`url(#${satGradId})`}
            stroke={isDark ? '#C9E8FF' : '#F5F5F2'}
            strokeWidth="0.45"
          />
        </g>
      </svg>
    </span>
  );
};
