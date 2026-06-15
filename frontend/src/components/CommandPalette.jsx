import { useState, useEffect, useRef } from 'react';

export default function CommandPalette({ isOpen, onClose, onNavigate, playlists, onResetHistory, onDisconnectServices, connectedServices }) {
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef(null);

  // Focus input on mount
  useEffect(() => {
    setTimeout(() => {
      if (inputRef.current) inputRef.current.focus();
    }, 50);
  }, []);

  // Compute actions and filter results dynamically on every render (pure derivation)
  const actions = [
    { id: 'nav_home', title: 'Go to Landing Page', category: 'Navigation', icon: 'web', action: () => { onNavigate('landing'); onClose(); } },
    { id: 'nav_onboarding', title: 'Start New Transfer (Onboarding)', category: 'Navigation', icon: 'sync', action: () => { onNavigate('onboarding'); onClose(); } },
    { id: 'nav_dashboard', title: 'Open Home Dashboard', category: 'Navigation', icon: 'home', action: () => { onNavigate('dashboard'); onClose(); } },
    { id: 'nav_history', title: 'View Migration History', category: 'Navigation', icon: 'history', action: () => { onNavigate('history'); onClose(); } },
  ];

  if (playlists && playlists.length > 0) {
    actions.push({ id: 'action_reset', title: 'Reset Migration History Data', category: 'Danger Zone', icon: 'restart_alt', action: () => { if (confirm('Are you sure you want to clear your local migration history?')) { onResetHistory(); onClose(); } } });
  }

  if (connectedServices && (connectedServices.spotify || connectedServices.youtubeMusic)) {
    actions.push({ id: 'action_disconnect', title: 'Disconnect Spotify & YT Music Accounts', category: 'Danger Zone', icon: 'link_off', action: () => { if (confirm('Are you sure you want to disconnect accounts?')) { onDisconnectServices(); onClose(); } } });
  }

  const playlistItems = playlists.map(pl => ({
    id: `pl_${pl.id}`,
    title: `Transfer Playlist: ${pl.name}`,
    category: 'Playlists Available',
    icon: 'queue_music',
    action: () => {
      onNavigate('dashboard', pl.id);
      onClose();
    }
  }));

  const allItems = [...actions, ...playlistItems];
  const results = !query
    ? allItems.slice(0, 6)
    : allItems.filter(item =>
        item.title.toLowerCase().includes(query.toLowerCase()) ||
        item.category.toLowerCase().includes(query.toLowerCase())
      );

  // Global keydown listeners for keyboard navigation when Command Palette is open
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape' || event.key === 'Esc') {
        event.preventDefault();
        onClose();
      } else if (event.key === 'ArrowDown') {
        event.preventDefault();
        setSelectedIndex((prev) => (results.length > 0 ? (prev + 1) % results.length : 0));
      } else if (event.key === 'ArrowUp') {
        event.preventDefault();
        setSelectedIndex((prev) => (results.length > 0 ? (prev - 1 + results.length) % results.length : 0));
      } else if (event.key === 'Enter') {
        event.preventDefault();
        if (results[selectedIndex]) {
          results[selectedIndex].action();
        }
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, results, selectedIndex, onClose]);

  if (!isOpen) return null;

  return (
    <div 
      className="fixed inset-0 z-[100] flex items-start justify-center pt-[100px] px-4 bg-black/60 backdrop-blur-sm"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div className="w-full max-w-2xl bg-surface-container-high border border-outline-variant rounded-xl overflow-hidden flex flex-col shadow-2xl animate-in fade-in slide-in-from-top-4 duration-200">
        
        {/* Search Header */}
        <div className="flex items-center gap-4 px-6 py-5 border-b border-outline-variant">
          <span className="material-symbols-outlined text-primary text-xl">search</span>
          <input 
            ref={inputRef}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            className="w-full bg-transparent border-none focus:ring-0 text-on-surface font-body-lg placeholder:text-on-surface-variant/50 outline-none" 
            placeholder="Search actions, playlists, or configurations..." 
            type="text"
          />
          <kbd className="hidden sm:inline-flex items-center px-2 py-1 bg-surface-container-highest border border-outline-variant rounded font-label-mono text-label-mono text-xs">ESC</kbd>
        </div>

        {/* Results Body */}
        <div className="p-3 max-h-[350px] overflow-y-auto custom-scrollbar">
          {results.length > 0 ? (
            <div>
              {/* Group items by category */}
              {Object.entries(
                results.reduce((groups, item) => {
                  const category = item.category;
                  if (!groups[category]) groups[category] = [];
                  groups[category].push(item);
                  return groups;
                }, {})
              ).map(([category, items]) => (
                <div key={category} className="mb-4 last:mb-0">
                  <div className="px-3 py-2 font-label-mono text-[10px] text-on-surface-variant/50 uppercase tracking-wider">{category}</div>
                  <div className="space-y-1 mt-1">
                    {items.map((item) => {
                      const flatIndex = results.indexOf(item);
                      const isSelected = flatIndex === selectedIndex;
                      return (
                        <button 
                          key={item.id}
                          onClick={item.action}
                          className={`w-full flex items-center justify-between px-3 py-3 rounded-lg group transition-all text-left ${
                            isSelected 
                              ? 'bg-primary/20 text-white border-l-2 border-primary pl-2.5' 
                              : 'hover:bg-primary/10'
                          }`}
                        >
                          <div className="flex items-center gap-3">
                            <span className={`material-symbols-outlined text-on-surface-variant group-hover:text-primary transition-colors text-lg ${
                              isSelected ? 'text-primary' : ''
                            }`}>
                              {item.icon}
                            </span>
                            <span className={`font-body-sm text-body-sm text-on-surface group-hover:text-white transition-colors ${
                              isSelected ? 'text-white font-bold' : ''
                            }`}>
                              {item.title}
                            </span>
                          </div>
                          <span className={`material-symbols-outlined text-on-surface-variant group-hover:text-white transition-opacity text-sm ${
                            isSelected ? 'opacity-100 text-white' : 'opacity-0 group-hover:opacity-100'
                          }`}>
                            double_arrow
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-10 text-on-surface-variant">
              <span className="material-symbols-outlined text-4xl block mb-2">find_in_page</span>
              <p className="font-body-sm">No results found for "{query}"</p>
            </div>
          )}
        </div>

        {/* Help Footer */}
        <div className="bg-surface-container-lowest px-6 py-3.5 flex items-center gap-6 text-[10px] text-on-surface-variant/50 border-t border-outline-variant font-mono uppercase tracking-wider">
          <div className="flex items-center gap-1">
            <span className="material-symbols-outlined text-xs">keyboard_arrow_up</span>
            <span className="material-symbols-outlined text-xs">keyboard_arrow_down</span>
            <span>Navigate</span>
          </div>
          <div className="flex items-center gap-1">
            <span className="material-symbols-outlined text-xs">keyboard_return</span>
            <span>Select</span>
          </div>
          <div className="ml-auto">
            <span>PlaylistBridge CLI v1.0</span>
          </div>
        </div>
        
      </div>
    </div>
  );
}
