// A smoked glass card for the dark photo stages: tinted fill, a sheen and a lit top edge.
// Plain CSS with no backdrop-filter: over drifting photos a live blur is redone every frame, and
// the WebGL liquid glass re-reads the page in JavaScript. Both made Chrome lag.
export default function GlassPanel({ ref, className = '', children }) {
  return (
    <div
      ref={ref}
      className={`rounded-3xl border border-white/15 bg-neutral-900/90 bg-linear-to-b from-white/[0.07] to-transparent shadow-[inset_0_1px_0_rgb(255_255_255/0.16),0_30px_60px_-20px_rgb(0_0_0/0.6)] ${className}`}
    >
      {children}
    </div>
  );
}
