import { useState } from 'react';

// Playlist cover, or a neutral tile when there is no artwork or it fails to load.
export default function Artwork({ src, alt = '', className = '' }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) {
    return (
      <div role="img" aria-label={alt} className={`${className} flex items-center justify-center bg-surface-container-highest text-on-surface-variant`}>
        <svg viewBox="0 0 24 24" className="w-1/3 max-w-10 h-auto" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
          <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
        </svg>
      </div>
    );
  }
  return <img loading="lazy" decoding="async" src={src} alt={alt} onError={() => setFailed(true)} className={`${className} object-cover`} />;
}
