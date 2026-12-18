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
      className={`pointer-events-none fixed inset-x-0 top-0 z-[2000] h-[2px] origin-left bg-gradient-to-r from-[#183D2B] via-[#24563B] to-[#8F252D] transition-opacity duration-150 ${
        active ? 'opacity-85' : 'opacity-0'
      }`}
    />
  );
}
