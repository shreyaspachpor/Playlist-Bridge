import { lazy, Suspense } from 'react';

// Liquid Glass UI's GlassLayer, loaded on demand. Put it first inside an element marked
// `data-glass-host`; until WebGL draws, that element keeps its own CSS look.
const GlassLayer = lazy(() => import('../liquid-glass/glass-layer'));

export default function Glass(props) {
  return (
    <Suspense fallback={null}>
      <GlassLayer {...props} />
    </Suspense>
  );
}
