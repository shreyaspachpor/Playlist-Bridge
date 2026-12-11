import { useRef } from 'react';
import { useInView } from 'motion/react';
import PhotoWall from './PhotoWall';

// A dark "stage" of drifting music photos; they only move while the stage is on screen.
// `dark` scopes the dark theme here: the panels over these photos are always dark, so text must be light.
export default function PhotoStage({ id, className = '', children }) {
  const ref = useRef(null);
  const inView = useInView(ref, { margin: '-40px' });

  return (
    <div ref={ref} id={id} className={`dark relative isolate overflow-hidden rounded-[2rem] bg-neutral-950 text-on-surface ${className}`}>
      <PhotoWall paused={!inView} />
      <div className="relative">{children}</div>
    </div>
  );
}
