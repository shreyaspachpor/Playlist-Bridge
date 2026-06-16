import { useState, useEffect } from 'react';
import axios from 'axios';

export default function ManualMatchModal({ isOpen, onClose, track, onResolve, platform }) {
  const [searchQuery, setSearchQuery] = useState(track ? `${track.title} ${track.artist}` : '');
  const [selectedAlt, setSelectedAlt] = useState(null);
  const [filteredAlts, setFilteredAlts] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (!isOpen || !track) return;
    
    // Set initial list from track alternatives if any, or default to empty
    setFilteredAlts(track.alternatives || []);
    if (track.alternatives && track.alternatives.length > 0) {
      setSelectedAlt(track.alternatives[0]);
    } else {
      setSelectedAlt(null);
    }
  }, [track, isOpen]);

  useEffect(() => {
    if (!isOpen || !searchQuery.trim()) return;

    const delayDebounce = setTimeout(async () => {
      setIsLoading(true);
      try {
        const res = await axios.get('/api/search', {
          params: {
            query: searchQuery,
            platform: platform || 'spotify'
          }
        });
        setFilteredAlts(res.data);
        if (res.data.length > 0) {
          setSelectedAlt(res.data[0]);
        } else {
          setSelectedAlt(null);
        }
      } catch (err) {
        console.error("Error searching platform tracks:", err);
      } finally {
        setIsLoading(false);
      }
    }, 450);

    return () => clearTimeout(delayDebounce);
  }, [searchQuery, platform, isOpen]);

  if (!isOpen || !track) return null;

  const handleSearchChange = (e) => {
    setSearchQuery(e.target.value);
  };

  const handleApply = () => {
    if (selectedAlt) {
      onResolve(track.id, selectedAlt);
      onClose();
    }
  };

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm">
      <div className="w-full max-w-2xl bg-surface-container-high border border-outline-variant rounded-xl overflow-hidden flex flex-col shadow-2xl animate-in fade-in zoom-in-95 duration-200">
        
        {/* Modal Header */}
        <div className="flex justify-between items-center px-6 py-5 border-b border-outline-variant">
          <div>
            <span className="font-label-mono text-label-mono text-primary uppercase tracking-widest">Manual Match Engine</span>
            <h2 className="font-headline-md text-headline-md text-on-surface mt-1">Resolve Match Gaps</h2>
          </div>
          <button 
            onClick={onClose} 
            className="material-symbols-outlined text-on-surface-variant hover:text-on-surface transition-colors p-1"
          >
            close
          </button>
        </div>

        {/* Modal Content */}
        <div className="p-6 flex-grow space-y-6 max-h-[70vh] overflow-y-auto custom-scrollbar">
          
          {/* Failed Song Card */}
          <div className="bg-error-container/10 border border-error/30 rounded-xl p-4 flex items-start gap-4">
            <span className="material-symbols-outlined text-error text-4xl p-2 bg-error-container/20 rounded-lg">warning</span>
            <div className="flex-grow">
              <span className="font-label-mono text-[10px] text-error uppercase">Original Song (Unresolved)</span>
              <h3 className="font-body-sm text-body-sm font-bold text-on-surface">{track.title}</h3>
              <p className="text-xs text-on-surface-variant italic mt-0.5">{track.artist} — {track.album}</p>
              <div className="flex items-center gap-2 mt-2">
                <span className="text-[10px] bg-error/25 text-error px-2 py-0.5 rounded font-label-mono uppercase">Reason: {track.reason}</span>
                <span className="text-[10px] text-on-surface-variant/60 font-mono">Duration: {track.duration}</span>
              </div>
            </div>
          </div>

          {/* Search bar simulation */}
          <div className="space-y-2">
            <label className="block font-label-mono text-label-mono text-on-surface-variant uppercase">Search Destination Repository ({platform})</label>
            <div className="relative">
              <span className="material-symbols-outlined absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant text-[18px]">search</span>
              <input 
                value={searchQuery}
                onChange={handleSearchChange}
                className="w-full bg-surface-container-lowest border border-outline-variant rounded-lg py-3 pl-10 pr-4 text-body-sm focus:border-primary focus:ring-1 focus:ring-primary transition-all outline-none text-on-surface" 
                placeholder={`Search ${platform} tracks...`} 
                type="text"
              />
            </div>
          </div>

          {/* Matches List */}
          <div className="space-y-3">
            <div className="flex justify-between items-center">
              <span className="font-label-mono text-label-mono text-on-surface-variant uppercase">Matches Found ({filteredAlts.length})</span>
              <span className="text-[10px] text-on-surface-variant/40 font-mono">Sorted by confidence</span>
            </div>
            
            <div className="space-y-2">
              {isLoading ? (
                <div className="text-center py-10 glass-card rounded-xl border border-outline-variant text-on-surface-variant flex flex-col items-center justify-center gap-3">
                  <div className="w-8 h-8 border-4 border-primary border-t-transparent rounded-full animate-spin"></div>
                  <p className="font-body-sm text-xs">Searching {platform || 'platform'}...</p>
                </div>
              ) : filteredAlts.length > 0 ? (
                filteredAlts.map((alt) => {
                  const isSelected = selectedAlt?.id === alt.id;
                  return (
                    <div 
                      key={alt.id}
                      onClick={() => setSelectedAlt(alt)}
                      className={`glass-card p-4 rounded-xl flex items-center justify-between border cursor-pointer transition-all duration-200 group ${
                        isSelected 
                          ? 'border-primary/50 bg-primary/10 glow-green' 
                          : 'border-outline-variant hover:border-on-surface-variant/40'
                      }`}
                    >
                      <div className="flex items-center gap-4">
                        <div className={`w-8 h-8 rounded-full flex items-center justify-center ${
                          isSelected ? 'bg-primary/20 text-primary' : 'bg-surface-container-highest text-on-surface-variant group-hover:text-on-surface'
                        }`}>
                          <span className="material-symbols-outlined text-lg">
                            {isSelected ? 'check_circle' : 'play_arrow'}
                          </span>
                        </div>
                        <div>
                          <h4 className="font-body-sm text-body-sm font-bold text-on-surface">{alt.title}</h4>
                          <p className="text-xs text-on-surface-variant">{alt.artist} — {alt.album} ({alt.duration})</p>
                        </div>
                      </div>
                      <div className="text-right">
                        <span className={`font-label-mono text-label-mono font-bold px-2 py-0.5 rounded ${
                          alt.confidence >= 90 
                            ? 'bg-primary/20 text-primary' 
                            : alt.confidence >= 80 
                            ? 'bg-yellow-500/20 text-yellow-500' 
                            : 'bg-on-surface-variant/20 text-on-surface-variant'
                        }`}>
                          {alt.confidence}% Match
                        </span>
                      </div>
                    </div>
                  );
                })
              ) : (
                <div className="text-center py-10 glass-card rounded-xl border border-dashed border-outline-variant text-on-surface-variant">
                  <span className="material-symbols-outlined text-4xl block mb-2">sentiment_dissatisfied</span>
                  <p className="font-body-sm">No alternative matches found for "{searchQuery}"</p>
                  <p className="text-xs mt-1 text-on-surface-variant/60">Try modifying the search keywords above.</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="px-6 py-4 bg-surface-container border-t border-outline-variant flex gap-3 justify-end">
          <button 
            onClick={onClose}
            className="px-6 py-2.5 rounded-lg border border-outline text-on-surface hover:bg-surface-container-highest transition-colors font-body-sm"
          >
            Cancel
          </button>
          <button 
            disabled={!selectedAlt}
            onClick={handleApply}
            className={`px-8 py-2.5 rounded-lg font-bold font-body-sm flex items-center gap-2 transition-all ${
              selectedAlt 
                ? 'bg-primary text-on-primary hover:opacity-90 active:scale-95' 
                : 'bg-surface-container-highest text-on-surface-variant/40 cursor-not-allowed'
            }`}
          >
            <span>Apply Selected Match</span>
            <span className="material-symbols-outlined text-sm">double_arrow</span>
          </button>
        </div>
        
      </div>
    </div>
  );
}
