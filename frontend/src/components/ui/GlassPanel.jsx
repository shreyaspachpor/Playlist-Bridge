import { useEffect, useRef } from 'react';
import Glass from './Glass';

// A card that becomes clear liquid glass over `backdrop` (a selector of the element behind it).
// Until WebGL draws, and where it can't, the frosted CSS look below stays.
// `live`: the backdrop is moving. The glass then re-reads it a few times a second. Its own `live`
// mode re-reads every frame, which cost a quarter of the main thread and made Chrome lag;
// under this much tint and blur a 400 ms old picture looks the same.
const REFRESH_MS = 400;

export default function GlassPanel({ ref, backdrop, live = false, className = '', children }) {
  const own = useRef(null);
  const host = ref ?? own;

  useEffect(() => {
    if (!live) return;
    const id = setInterval(() => host.current?.dispatchEvent(new Event('glass-measure')), REFRESH_MS);
    return () => clearInterval(id);
  }, [live, host]);

  return (
    <div ref={host} data-glass-host className={`rounded-3xl border border-white/15 bg-surface/80 shadow-2xl backdrop-blur-xl ${className}`}>
      <Glass material="clear" backdrop={backdrop} swell={false} pull={false} tint={0.78} blur={10} />
      {children}
    </div>
  );
}
