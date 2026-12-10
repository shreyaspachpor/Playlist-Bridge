import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, m, useInView, useReducedMotion } from 'motion/react';
import { SpotifyLogo, YouTubeMusicLogo } from './ui/BrandLogos';
import Glass from './ui/Glass';

const SONGS = [
  { title: 'Blinding Lights', artist: 'The Weeknd', time: '3:20', cover: 'stage-lights' },
  { title: 'Lag Ja Gale', artist: 'Lata Mangeshkar', time: '3:50', cover: 'vintage-mic' },
  { title: 'Levitating', artist: 'Dua Lipa', time: '3:23', cover: 'dj-decks' },
  { title: 'Rare Remix (Live 1994)', artist: 'Unknown Artist', time: '5:12', cover: 'small-stage', miss: true },
  { title: 'As It Was', artist: 'Harry Styles', time: '2:47', cover: 'cassette' },
  { title: 'Heat Waves', artist: 'Glass Animals', time: '3:58', cover: 'orange-crowd' },
];
const STEP_MS = 900;
const HOLD_MS = 2600;

function Status({ state }) {
  return (
    <AnimatePresence mode="popLayout" initial={false}>
      <m.span
        key={state}
        initial={{ opacity: 0, scale: 0.85 }}
        animate={{ opacity: 1, scale: 1 }}
        exit={{ opacity: 0, scale: 0.85 }}
        className="inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap"
      >
        {state === 'waiting' && <span className="text-on-surface-variant/60">Waiting</span>}
        {state === 'searching' && (
          <>
            <span className="size-3 rounded-full border-2 border-on-surface-variant/30 border-t-on-surface animate-spin" />
            <span className="text-on-surface-variant">Searching</span>
          </>
        )}
        {state === 'added' && (
          <>
            <svg viewBox="0 0 16 16" className="size-3.5 text-youtube" aria-hidden="true"><path fill="currentColor" d="M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0Zm3.53 5.47a.75.75 0 0 0-1.06 0L7 8.94 5.53 7.47a.75.75 0 1 0-1.06 1.06l2 2a.75.75 0 0 0 1.06 0l4-4a.75.75 0 0 0 0-1.06Z" /></svg>
            <span className="text-on-surface">Added</span>
          </>
        )}
        {state === 'review' && (
          <span className="rounded-full border border-error/40 bg-error-container px-2 py-0.5 text-error">Needs review</span>
        )}
      </m.span>
    </AnimatePresence>
  );
}

// `glassBackdrop`: selector of the element the glass card bends (the photo wall behind it).
export default function TransferDemo({ glassBackdrop, glassLive = false }) {
  const ref = useRef(null);
  const inView = useInView(ref, { margin: '-80px' });
  const reduce = useReducedMotion();
  // step = index of the song being searched; SONGS.length means the run is finished.
  const [step, setStep] = useState(reduce ? SONGS.length : 0);

  useEffect(() => {
    if (reduce || !inView) return;
    const done = step >= SONGS.length;
    const t = setTimeout(() => setStep(done ? 0 : step + 1), done ? HOLD_MS : STEP_MS);
    return () => clearTimeout(t);
  }, [step, inView, reduce]);

  const added = SONGS.slice(0, step).filter((s) => !s.miss).length;
  const progress = Math.min(step, SONGS.length) / SONGS.length;

  return (
    <div ref={ref} data-glass-host className="w-full rounded-3xl border border-white/15 bg-surface/80 text-left shadow-2xl backdrop-blur-xl">
      {glassBackdrop && (
        <Glass material="clear" backdrop={glassBackdrop} live={glassLive} swell={false} pull={false} tint={0.78} blur={10} />
      )}
      <div className="flex items-center justify-between gap-3 border-b border-outline-variant px-5 py-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <SpotifyLogo className="size-5 shrink-0 text-spotify" />
          <span className="truncate text-sm font-semibold">Summer Hits</span>
        </div>
        <svg viewBox="0 0 24 24" className="size-4 shrink-0 text-on-surface-variant" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="truncate text-sm font-semibold">Summer Hits</span>
          <YouTubeMusicLogo className="size-5 shrink-0 text-youtube" />
        </div>
      </div>

      <ol className="divide-y divide-outline-variant">
        {SONGS.map((s, i) => {
          const state = i < step ? (s.miss ? 'review' : 'added') : i === step ? 'searching' : 'waiting';
          return (
            <li key={s.title} className="grid grid-cols-[2.5rem_1fr_auto] items-center gap-3 px-5 py-2.5 sm:grid-cols-[2.5rem_1fr_3rem_7.5rem]">
              {/* The cover comes into colour as the song is found. */}
              <img
                src={`/img/covers/${s.cover}.webp`}
                alt=""
                width="40"
                height="40"
                decoding="async"
                className={`size-10 rounded-lg object-cover transition-[filter,opacity] duration-500 ${
                  state === 'waiting' ? 'grayscale opacity-50' : state === 'searching' ? 'grayscale-[50%] animate-pulse' : ''
                }`}
              />
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{s.title}</span>
                <span className="block truncate text-xs text-on-surface-variant">{s.artist}</span>
              </span>
              <span className="hidden font-mono text-xs text-on-surface-variant sm:block">{s.time}</span>
              <span className="flex justify-end"><Status state={state} /></span>
            </li>
          );
        })}
      </ol>

      <div className="flex items-center gap-4 border-t border-outline-variant px-5 py-4">
        <div className="h-1 flex-1 overflow-hidden rounded-full bg-surface-container-highest">
          <m.div
            className="h-full origin-left rounded-full bg-on-surface"
            initial={false}
            animate={{ scaleX: progress }}
            transition={{ type: 'spring', stiffness: 120, damping: 24 }}
          />
        </div>
        <span className="font-mono text-xs text-on-surface-variant">
          {added} of {SONGS.length} added
        </span>
      </div>
    </div>
  );
}
