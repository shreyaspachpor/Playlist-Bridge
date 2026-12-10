import { useRef } from 'react';
import { useInView, useReducedMotion } from 'motion/react';
import PhotoWall from './ui/PhotoWall';
import TransferDemo from './TransferDemo';

// The landing page's one loud moment: drifting music photos, with the live transfer demo
// floating over them as liquid glass that bends the photos as they pass.
export default function HeroStage() {
  const ref = useRef(null);
  const inView = useInView(ref, { margin: '-40px' });
  const reduce = useReducedMotion();
  const moving = inView && !reduce;

  return (
    <div
      ref={ref}
      id="hero-stage"
      // `dark` scopes the dark theme tokens here: the glass over these photos is always dark,
      // so its text must be light in either page theme.
      className="dark relative isolate overflow-hidden rounded-[2rem] bg-neutral-950 px-4 py-10 text-on-surface sm:px-8 sm:py-14"
    >
      <PhotoWall paused={!moving} />
      <div className="relative">
        {/* Repaint what the glass bends every frame only while the photos are moving. */}
        <TransferDemo glassBackdrop="#hero-stage" glassLive={moving} />
      </div>
    </div>
  );
}
