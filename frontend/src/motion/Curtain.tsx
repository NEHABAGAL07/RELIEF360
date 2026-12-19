import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';

/**
 * Lightweight, non-blocking top route indicator.
 * Actual route loading states display the spinning RELIEF360 emblem cleanly via Suspense.
 */
export function Curtain() {
  const { pathname } = useLocation();
  const [active, setActive] = useState(false);

  useEffect(() => {
    setActive(true);
    const timer = window.setTimeout(() => setActive(false), 160);
    return () => window.clearTimeout(timer);
  }, [pathname]);

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none fixed inset-x-0 top-0 z-[2000] h-[2px] origin-left bg-gradient-to-r from-[#3b82f6] via-[#38bdf8] to-[#2dd4bf] transition-opacity duration-150 ${
        active ? 'opacity-85' : 'opacity-0'
      }`}
    />
  );
}
