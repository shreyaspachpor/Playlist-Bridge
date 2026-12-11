// The PlaylistBridge mark: a bridge from a Spotify-green pier to a YouTube-red one. Its hangers
// are an equalizer that plays while the logo link (.brand-link) is hovered; see index.css.
export default function BrandMark({ className = '' }) {
  return (
    <svg viewBox="0 0 32 32" className={className} fill="none" aria-hidden="true">
      <path d="M4 25C8 6 24 6 28 25" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      <g stroke="currentColor" strokeWidth="2.6" strokeLinecap="round">
        <path className="brand-bar" d="M11.5 25v-7" />
        <path className="brand-bar" d="M16 25v-11" />
        <path className="brand-bar" d="M20.5 25v-7" />
      </g>
      <circle cx="4" cy="25" r="3.4" className="fill-spotify" />
      <circle cx="28" cy="25" r="3.4" className="fill-youtube" />
    </svg>
  );
}
