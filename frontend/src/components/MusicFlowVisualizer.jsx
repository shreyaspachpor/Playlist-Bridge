import { useEffect, useRef } from 'react';

export default function MusicFlowVisualizer({ isTransferring = true, progress = 0, direction = 'spotify_to_youtube' }) {
  const containerRef = useRef(null);
  const isYtToSp = direction === 'youtube_to_spotify';

  useEffect(() => {
    if (!isTransferring || !containerRef.current) return;

    const container = containerRef.current;
    
    const createParticle = () => {
      const p = document.createElement('div');
      p.className = 'particle absolute w-1 h-1 rounded-full filter blur-[1px] opacity-0 top-1/2 -translate-y-1/2';
      // Pick a color from source (left) or target (right) themes
      const colors = isYtToSp ? ['#ff0000', '#1db954', '#ffb4a8'] : ['#1db954', '#ff0000', '#ffb4a8'];
      const color = colors[Math.floor(Math.random() * colors.length)];
      p.style.backgroundColor = color;
      p.style.boxShadow = `0 0 8px ${color}`;
      
      const jitter = (Math.random() - 0.5) * 40;
      const duration = 1.5 + Math.random() * 2;
      const delay = Math.random() * 0.5;
      
      // Always flow left to right (source is left, destination is right)
      const animName = 'flow-bridge';
      p.style.animation = `${animName} ${duration}s linear ${delay}s infinite`;
      p.style.marginTop = `${jitter}px`;
      
      if (container) container.appendChild(p);

      // Clean up after it runs
      setTimeout(() => {
        if (p && p.parentNode === container) {
          p.remove();
        }
      }, (delay + duration) * 1000);
    };

    const createPacket = () => {
      const packet = document.createElement('div');
      // Flowing left-to-right from source to target
      const gradient = isYtToSp 
        ? 'linear-gradient(to right, transparent, #ffb4a8, #1db954)' 
        : 'linear-gradient(to right, transparent, #1db954, #ffb4a8)';
      packet.className = 'data-packet absolute h-[1px] opacity-40 top-1/2 -translate-y-1/2';
      packet.style.background = gradient;
      const width = 40 + Math.random() * 80;
      packet.style.width = `${width}px`;
      
      const jitter = (Math.random() - 0.5) * 20;
      const duration = 1.2 + Math.random() * 1.5;
      
      const animName = 'flow-bridge';
      packet.style.animation = `${animName} ${duration}s ease-in-out infinite`;
      packet.style.marginTop = `${jitter}px`;
      
      if (container) container.appendChild(packet);
      
      setTimeout(() => {
        if (packet && packet.parentNode === container) {
          packet.remove();
        }
      }, duration * 1000);
    };

    // Spawn periodically
    const particleInterval = setInterval(createParticle, 300);
    const packetInterval = setInterval(createPacket, 800);

    // Initial particles
    for (let i = 0; i < 8; i++) createParticle();

    return () => {
      clearInterval(particleInterval);
      clearInterval(packetInterval);
      if (container) {
        container.innerHTML = '';
      }
    };
  }, [isTransferring, direction, isYtToSp]);

  const spotifyNode = (
    <div className="z-10 flex flex-col items-center gap-3">
      <div className="w-16 h-16 rounded-full bg-[#1db954]/20 border border-[#1db954]/50 flex items-center justify-center shadow-[0_0_30px_rgba(29,185,84,0.2)]">
        <svg viewBox="0 0 24 24" className="w-8 h-8 text-[#1db954]" fill="currentColor">
          <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.511 17.306c-.221.362-.689.479-1.051.258-2.884-1.762-6.516-2.161-10.793-1.183-.414.095-.828-.163-.923-.578-.095-.414.163-.828.578-.923 4.69-1.071 8.687-.621 11.931 1.375.362.221.479.689.258 1.051zm1.471-3.255c-.278.452-.868.599-1.32.321-3.3-2.029-8.331-2.617-12.233-1.433-.51.155-1.042-.134-1.197-.644-.155-.51.134-1.042.644-1.197 4.453-1.352 10.003-.687 13.784 1.636.452.278.599.868.322 1.32zm.116-3.414C15.19 8.243 8.704 8.028 4.931 9.174c-.604.183-1.24-.162-1.423-.766-.183-.604.162-1.24.766-1.423 4.317-1.31 11.488-1.06 16.079 1.666.544.323.723 1.026.4 1.57-.323.544-1.026.723-1.57.4z"/>
        </svg>
      </div>
      <span className="text-xs font-mono text-on-surface-variant uppercase tracking-widest">Spotify</span>
    </div>
  );

  const youtubeNode = (
    <div className="z-10 flex flex-col items-center gap-3">
      <div className="w-16 h-16 rounded-full bg-[#ff0000]/20 border border-[#ff0000]/50 flex items-center justify-center shadow-[0_0_30px_rgba(255,0,0,0.2)]">
        <svg viewBox="0 0 24 24" className="w-8 h-8 text-[#ff0000]" fill="currentColor">
          <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
        </svg>
      </div>
      <span className="text-xs font-mono text-on-surface-variant uppercase tracking-widest">YT Music</span>
    </div>
  );

  const lineGradientClass = isYtToSp
    ? "from-[#ff0000]/20 via-primary/40 to-[#1db954]/20"
    : "from-[#1db954]/20 via-primary/40 to-[#ff0000]/20";

  return (
    <div id="music-bridge-container" className="relative w-full h-48 overflow-hidden rounded-xl bg-surface-container-lowest border border-outline-variant/30 flex items-center justify-between px-12 md:px-20">
      {direction === 'youtube_to_spotify' ? youtubeNode : spotifyNode}

      {/* Bridge Path with Progress Indicator */}
      <div className={`absolute inset-x-0 top-1/2 -translate-y-1/2 h-[2px] bg-gradient-to-r ${lineGradientClass} mx-28 md:mx-36 flex items-center justify-center pointer-events-none`}>
        {progress > 0 && (
          <span className="bg-surface-container-high/90 backdrop-blur-md px-3 py-1 rounded-full text-[10px] font-mono text-primary border border-primary/20 shadow-lg animate-pulse font-bold pointer-events-auto">
            {progress}%
          </span>
        )}
      </div>
      
      {/* Particles Layer */}
      <div ref={containerRef} id="particle-bridge" className="absolute inset-0 pointer-events-none"></div>

      {direction === 'youtube_to_spotify' ? spotifyNode : youtubeNode}
    </div>
  );
}
