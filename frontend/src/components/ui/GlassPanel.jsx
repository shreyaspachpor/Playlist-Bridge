import Glass from './Glass';

// A card that becomes clear liquid glass over `backdrop` (a selector of the element behind it).
// Until WebGL draws, and where it can't, the frosted CSS look below stays.
export default function GlassPanel({ ref, backdrop, live = false, className = '', children }) {
  return (
    <div ref={ref} data-glass-host className={`rounded-3xl border border-white/15 bg-surface/80 shadow-2xl backdrop-blur-xl ${className}`}>
      <Glass material="clear" backdrop={backdrop} live={live} swell={false} pull={false} tint={0.78} blur={10} />
      {children}
    </div>
  );
}
