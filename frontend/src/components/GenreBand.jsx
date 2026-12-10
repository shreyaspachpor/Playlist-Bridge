// A slow band of genre tiles under the hero. Listed twice and moved by -50% (index.css) so it
// loops without a seam; hovering pauses it.
const GENRES = [
  ['vintage-mic', 'Bollywood classics'],
  ['singer-teal', 'Indie'],
  ['boombox', 'Hip-hop'],
  ['cassette', 'Lo-fi'],
  ['guitarist', 'Rock'],
  ['saxophone', 'Jazz'],
  ['dj-decks', 'Electronic'],
  ['acoustic', 'Acoustic'],
  ['heart-hands', 'Pop'],
  ['orange-crowd', 'Festival anthems'],
  ['turntable', 'Vinyl rips'],
  ['mic-teal', 'Live sessions'],
];

export default function GenreBand() {
  return (
    <section className="overflow-hidden border-t border-outline-variant py-16 md:py-24">
      <div className="mx-auto mb-10 flex max-w-container-max items-end justify-between gap-6 px-5 md:px-6">
        <h2 className="text-3xl md:text-4xl font-semibold tracking-[-0.03em]">Any genre, any era.</h2>
        <p className="hidden max-w-sm text-on-surface-variant md:block">
          Old film songs, live cuts, regional hits. If a song is on both services, PlaylistBridge can find it.
        </p>
      </div>
      <div className="group/band [mask-image:linear-gradient(to_right,transparent,black_6%,black_94%,transparent)]">
        <ul className="genre-marquee flex w-max gap-4 pr-4 group-hover/band:[animation-play-state:paused]">
          {[...GENRES, ...GENRES].map(([photo, label], i) => (
            <li
              key={i}
              aria-hidden={i >= GENRES.length || undefined}
              className="group/tile relative size-40 shrink-0 overflow-hidden rounded-3xl md:size-52"
            >
              <img
                src={`/img/wall/${photo}.webp`}
                alt=""
                width="240"
                height="240"
                loading="lazy"
                decoding="async"
                className="size-full object-cover transition-transform duration-700 ease-out group-hover/tile:scale-110"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/10 to-transparent" />
              <span className="absolute inset-x-4 bottom-3 text-sm font-semibold text-white md:text-base">{label}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
