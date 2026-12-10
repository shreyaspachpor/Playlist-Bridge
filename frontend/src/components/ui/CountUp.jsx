import { useEffect, useState } from 'react';
import { useReducedMotion } from 'motion/react';

// Counts from 0 up to `value` (ease-out) when it appears or changes.
export default function CountUp({ value = 0, suffix = '', duration = 900 }) {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(0);

  useEffect(() => {
    if (reduce) return;
    let raf;
    const start = performance.now();
    const tick = (now) => {
      const p = Math.min(1, (now - start) / duration);
      setShown(value * (1 - (1 - p) ** 3));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, duration, reduce]);

  const n = reduce ? value : shown;
  return <>{Number.isInteger(value) ? Math.round(n) : n.toFixed(1)}{suffix}</>;
}
