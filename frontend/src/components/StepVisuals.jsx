import { m } from 'motion/react';
import { SpotifyLogo, YouTubeMusicLogo } from './ui/BrandLogos';

// Small illustrations for "How it works". Each plays its step once when scrolled into view.
const ease = [0.22, 1, 0.36, 1];
const inView = { initial: 'hidden', whileInView: 'show', viewport: { once: true, amount: 0.6 } };

function Check({ className = '' }) {
  return (
    <svg viewBox="0 0 16 16" className={className} aria-hidden="true">
      <path fill="currentColor" d="M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0Zm3.53 5.47a.75.75 0 0 0-1.06 0L7 8.94 5.53 7.47a.75.75 0 1 0-1.06 1.06l2 2a.75.75 0 0 0 1.06 0l4-4a.75.75 0 0 0 0-1.06Z" />
    </svg>
  );
}

// Both accounts, joined by a line that draws itself, then a check.
export function ConnectVisual() {
  return (
    <m.div {...inView} className="relative flex items-center" aria-hidden="true">
      <m.span
        variants={{ hidden: { x: 16, opacity: 0 }, show: { x: 0, opacity: 1, transition: { duration: 0.6, ease } } }}
        className="grid size-16 place-items-center rounded-2xl bg-spotify text-black shadow-lg"
      >
        <SpotifyLogo className="size-9" />
      </m.span>
      <svg viewBox="0 0 96 8" className="h-2 w-24 text-on-surface-variant">
        <m.path
          d="M2 4h92"
          stroke="currentColor"
          strokeWidth="2"
          strokeDasharray="4 5"
          fill="none"
          variants={{ hidden: { pathLength: 0 }, show: { pathLength: 1, transition: { delay: 0.45, duration: 0.7, ease } } }}
        />
      </svg>
      <m.span
        variants={{ hidden: { x: -16, opacity: 0 }, show: { x: 0, opacity: 1, transition: { duration: 0.6, ease } } }}
        className="grid size-16 place-items-center rounded-2xl bg-youtube text-white shadow-lg"
      >
        <YouTubeMusicLogo className="size-9" />
      </m.span>
      <m.span
        variants={{ hidden: { scale: 0, opacity: 0 }, show: { scale: 1, opacity: 1, transition: { delay: 1.1, type: 'spring', stiffness: 420, damping: 18 } } }}
        className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-surface p-0.5 text-on-surface"
      >
        <Check className="size-6" />
      </m.span>
    </m.div>
  );
}

// Three playlist covers fan out; the middle one is picked.
export function PickVisual() {
  const covers = [
    { src: 'cassette', x: -72, r: -12 },
    { src: 'orange-crowd', x: 72, r: 12 },
    { src: 'dj-decks', x: 0, r: 0, picked: true },
  ];
  return (
    <m.div {...inView} className="relative h-32 w-32" aria-hidden="true">
      {covers.map((c) => (
        <m.div
          key={c.src}
          variants={{
            hidden: { x: 0, rotate: 0, scale: 0.9 },
            show: { x: c.x, rotate: c.r, scale: c.picked ? 1.08 : 0.92, transition: { type: 'spring', stiffness: 160, damping: 16, delay: 0.15 } },
          }}
          className={`absolute inset-0 overflow-hidden rounded-2xl shadow-xl ${c.picked ? 'z-10 ring-2 ring-spotify' : 'opacity-80'}`}
        >
          <img src={`/img/wall/${c.src}.webp`} alt="" width="240" height="240" loading="lazy" decoding="async" className="size-full object-cover" />
          {c.picked && (
            <m.span
              variants={{ hidden: { scale: 0 }, show: { scale: 1, transition: { delay: 0.7, type: 'spring', stiffness: 420, damping: 18 } } }}
              className="absolute right-2 top-2 rounded-full bg-black/40 text-spotify"
            >
              <Check className="size-6" />
            </m.span>
          )}
        </m.div>
      ))}
    </m.div>
  );
}

// A missed song: its first suggestion gets chosen and the badge turns from red to matched.
export function ReviewVisual() {
  const fadeOut = { hidden: { opacity: 1 }, show: { opacity: 0, transition: { delay: 1.3, duration: 0.25 } } };
  const fadeIn = { hidden: { opacity: 0, scale: 0.8 }, show: { opacity: 1, scale: 1, transition: { delay: 1.4, type: 'spring', stiffness: 400, damping: 20 } } };
  return (
    <m.div {...inView} className="w-64 rounded-2xl border border-outline-variant bg-surface p-3 text-left shadow-xl" aria-hidden="true">
      <div className="flex items-center gap-3">
        <img src="/img/covers/small-stage.webp" alt="" width="40" height="40" loading="lazy" decoding="async" className="size-10 rounded-lg object-cover" />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">Rare Remix (Live 1994)</p>
          <div className="relative mt-0.5 h-5">
            <m.span variants={fadeOut} className="absolute left-0 rounded-full border border-error/40 bg-error-container px-2 text-xs text-error">Needs review</m.span>
            <m.span variants={fadeIn} className="absolute left-0 inline-flex items-center gap-1 text-xs font-medium text-on-surface">
              <Check className="size-3.5 text-youtube" /> Matched
            </m.span>
          </div>
        </div>
      </div>
      <div className="mt-3 space-y-1.5">
        {['Rare Remix (Live) · 5:09', 'Rare Remix (Remastered) · 4:58'].map((alt, i) => (
          <m.div
            key={alt}
            variants={{
              hidden: { opacity: 0, y: 6 },
              show: { opacity: 1, y: 0, transition: { delay: 0.3 + i * 0.15, duration: 0.4, ease } },
            }}
            className="relative flex items-center justify-between rounded-lg bg-surface-container-high px-2.5 py-1.5 text-xs text-on-surface-variant"
          >
            {alt}
            {i === 0 && (
              <m.span
                variants={{ hidden: { opacity: 0 }, show: { opacity: 1, transition: { delay: 1.1, duration: 0.3 } } }}
                className="absolute inset-0 rounded-lg ring-2 ring-on-surface"
              />
            )}
          </m.div>
        ))}
      </div>
    </m.div>
  );
}
