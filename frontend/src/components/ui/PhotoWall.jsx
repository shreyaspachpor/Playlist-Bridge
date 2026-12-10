// Three columns of music photos drifting in opposite directions, behind the hero's glass card.
// Each column is its list twice over, moved by -50% (index.css), so the loop has no seam.
const COLUMNS = [
  ['festival', 'vintage-mic', 'heart-hands', 'cassette', 'guitarist', 'turntable'],
  ['dj-decks', 'saxophone', 'orange-crowd', 'headphones', 'small-stage', 'fire-guitar'],
  ['smoke-singer', 'vinyl-shelf', 'stage-lights', 'acoustic', 'boombox', 'mic-teal'],
];

export default function PhotoWall({ paused = false }) {
  return (
    <div aria-hidden="true" className="absolute inset-0 grid grid-cols-3 gap-3 px-3 overflow-hidden">
      {COLUMNS.map((photos, c) => (
        <div
          key={c}
          className={`flex flex-col gap-3 pb-3 ${c === 1 ? 'photo-wall-down' : 'photo-wall-up'}`}
          style={{ animationDuration: `${64 + c * 10}s`, animationPlayState: paused ? 'paused' : 'running' }}
        >
          {[...photos, ...photos].map((name, i) => (
            <img
              key={i}
              src={`/img/wall/${name}.webp`}
              alt=""
              width="240"
              height="240"
              decoding="async"
              className="aspect-square w-full rounded-2xl object-cover"
            />
          ))}
        </div>
      ))}
      {/* Dims the photos so the card reads first; a plain colour, which the glass snapshot can paint. */}
      <div className="absolute inset-0 bg-black/35" />
    </div>
  );
}
