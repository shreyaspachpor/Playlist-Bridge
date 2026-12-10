import { useRef } from 'react';
import { useInView, useReducedMotion } from 'motion/react';
import PhotoWall from './PhotoWall';

// A dark "stage" of drifting music photos. Children get `moving` (true while it is on screen
// and motion is allowed) so glass over the photos repaints only while they actually move.
// `dark` scopes the dark theme here: glass over these photos is always dark, so text must be light.
export default function PhotoStage({ id, className = '', children }) {
  const ref = useRef(null);
  const inView = useInView(ref, { margin: '-40px' });
  const reduce = useReducedMotion();
  const moving = inView && !reduce;

  return (
    <div ref={ref} id={id} className={`dark relative isolate overflow-hidden rounded-[2rem] bg-neutral-950 text-on-surface ${className}`}>
      <PhotoWall paused={!moving} />
      <div className="relative">{typeof children === 'function' ? children(moving) : children}</div>
    </div>
  );
}
