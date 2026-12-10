import { lazy, Suspense } from 'react';

// The liquid-glass engine is large (WebGL), so it loads after first paint; until then
// the same pill control renders without the glass lens, with identical size and behaviour.
const GlassTabs = lazy(() => import('../liquid-glass/glass-tabs'));

const sizes = {
  sm: 'h-7 px-3 text-xs gap-1.5 [&_svg]:size-3.5',
  md: 'h-8 px-3.5 text-[13px] gap-1.5 [&_svg]:size-4',
  lg: 'h-10 px-4 text-sm gap-2 [&_svg]:size-4',
};

function PlainTabs({ options, value, onValueChange, size = 'md', className = '', ...aria }) {
  return (
    <div
      role="radiogroup"
      aria-label={aria['aria-label']}
      className={`relative isolate inline-flex items-center gap-1 rounded-full bg-black/[0.05] p-1 dark:bg-white/[0.08] ${className}`}
    >
      {options.map((o) => {
        const selected = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={selected}
            aria-label={o['aria-label']}
            onClick={() => onValueChange(o.value)}
            className={`relative inline-flex items-center justify-center rounded-full font-semibold whitespace-nowrap transition-colors ${sizes[size]} ${
              selected
                ? 'bg-white text-neutral-900 shadow-sm dark:bg-neutral-700 dark:text-white'
                : 'text-neutral-500 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-white'
            }`}
          >
            {o.icon && <span className="flex">{o.icon}</span>}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

export default function Tabs(props) {
  return (
    <Suspense fallback={<PlainTabs {...props} />}>
      <GlassTabs {...props} />
    </Suspense>
  );
}
