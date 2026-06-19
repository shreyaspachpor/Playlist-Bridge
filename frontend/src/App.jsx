import { useState, useEffect, useRef } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import axios from 'axios';
import { mockFaqs, SANDBOX_YOUTUBE_PLAYLISTS } from './mockData';
import MusicFlowVisualizer from './components/MusicFlowVisualizer';
import ManualMatchModal from './components/ManualMatchModal';
import CommandPalette from './components/CommandPalette';

// Configure backend API base URL dynamically based on environment
const API_BASE = import.meta.env.VITE_API_URL || '';
axios.defaults.baseURL = API_BASE;
axios.defaults.withCredentials = true;
axios.defaults.xsrfCookieName = 'playlistbridge_csrf';
axios.defaults.xsrfHeaderName = 'X-CSRF-Token';

// Helper to read cookies
function getCookie(name) {
  if (typeof document === 'undefined') return null;
  const value = `; ${document.cookie}`;
  const parts = value.split(`; ${name}=`);
  if (parts.length === 2) return parts.pop().split(';').shift();
  return null;
}

// Manually attach Session ID for cross-origin requests
axios.interceptors.request.use((config) => {
  const sessionToken = localStorage.getItem('playlistbridge_session');
  if (sessionToken) {
    config.headers['Authorization'] = `Bearer ${sessionToken}`;
  }
  return config;
}, (error) => {
  return Promise.reject(error);
});




export default function App() {
  const queryClient = useQueryClient();
  const isMac = typeof window !== 'undefined' && /Mac|iPod|iPhone|iPad/.test(navigator.userAgent);

  // Store backend API URL in localStorage so popup windows can access it
  localStorage.setItem('api_base_url', import.meta.env.VITE_API_URL || '');

  // Navigation & UI Routing
  const [activeRoute, setActiveRoute] = useState('landing'); // 'landing', 'onboarding', 'dashboard', 'transfer', 'report'

  const [searchQuery, setSearchQuery] = useState('');
  const [focusedPlaylist, setFocusedPlaylist] = useState(null); // Playlist details drawer
  const [activeTab, setActiveTab] = useState('home'); // Sidebar: 'home', 'history', 'services'
  const [notification, setNotification] = useState(null);
  const [isCmdPaletteOpen, setIsCmdPaletteOpen] = useState(false);

  // Authentication Credentials
  const [spotifyUsername, setSpotifyUsername] = useState('Guest');
  const [spotifyProfileImage, setSpotifyProfileImage] = useState(null);
  const [connectedServices, setConnectedServices] = useState({
    spotify: false,
    youtubeMusic: false,
    appleMusic: false,
    tidal: false
  });
  const [authLoading, setAuthLoading] = useState(false);
  const [ytDeviceCodeInfo, setYtDeviceCodeInfo] = useState(null);
  const ytPollRef = useRef(null);
  const spotifyPopupRef = useRef(null);
  // Guards the profile-sync effect from restoring the session right after a manual disconnect
  const isLoggingOutRef = useRef(false);

  // WebView/mobile redirect callback bypass: extract session_id from URL query params
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlSessionId = params.get('session_id');
    if (urlSessionId) {
      localStorage.setItem('playlistbridge_session', urlSessionId);
      // Remove session_id from URL bar to keep it clean
      params.delete('session_id');
      const newQuery = params.toString();
      const newPath = window.location.pathname + (newQuery ? `?${newQuery}` : '');
      window.history.replaceState({}, document.title, newPath);
      // Invalidate query to trigger immediate refetch with the new token
      queryClient.invalidateQueries({ queryKey: ['session'] });
    }
  }, [queryClient]);

  // Transfer direction: 'spotify_to_youtube' (existing) | 'youtube_to_spotify' (new)
  const [transferDirection, setTransferDirection] = useState(
    () => localStorage.getItem('transfer_direction') || 'spotify_to_youtube'
  );
  const changeDirection = (dir) => {
    setTransferDirection(dir);
    localStorage.setItem('transfer_direction', dir);
    setFocusedPlaylist(null);
    setSearchQuery('');
    queryClient.invalidateQueries({ queryKey: ['ytPlaylists'] });
  };


  // Onboarding Wizard step
  const [onboardingStep, setOnboardingStep] = useState(1);
  const [onboardingSelectedIds, setOnboardingSelectedIds] = useState([]);

  // Active Live Transfer Session State
  const [activeTransfer, setActiveTransfer] = useState(null);
  const activeTransferRef = useRef(null);
  useEffect(() => {
    activeTransferRef.current = activeTransfer;
  }, [activeTransfer]);

  const transferIntervalRef = useRef(null);
  const transferTimerRef = useRef(null);

  // Detailed post-migration report states
  const [currentReport, setCurrentReport] = useState(null);
  const [selectedFailedTrack, setSelectedFailedTrack] = useState(null);

  // Notification Banner Trigger
  const triggerNotification = (message, type = 'success') => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 4000);
  };

  // ----------------- REACT QUERY DATA ACCESS -----------------

  // 0. Fetch user session status on load / when connection status changes
  const { data: sessionData, isLoading: isSessionLoading } = useQuery({
    queryKey: ['session'],
    queryFn: async () => {
      const res = await axios.get('/api/auth/session');
      if (res.data && res.data.session_id) {
        localStorage.setItem('playlistbridge_session', res.data.session_id);
      }
      return res.data;
    },
    retry: false,
  });

  // Automatically update routing/profile based on sessionData
  useEffect(() => {
    if (!isSessionLoading && sessionData) {
      if (sessionData.valid && sessionData.spotify_connected && sessionData.youtube_connected) {
        setActiveRoute('dashboard');
        setConnectedServices(prev => ({
          ...prev,
          spotify: true,
          youtubeMusic: true,
        }));
        if (sessionData.username) {
          setSpotifyUsername(sessionData.username);
        }
        if (sessionData.profile_image) {
          setSpotifyProfileImage(sessionData.profile_image);
        }
      } else if (sessionData.valid && sessionData.spotify_connected) {
        setActiveRoute('onboarding');
        setOnboardingStep(2);
        setConnectedServices(prev => ({
          ...prev,
          spotify: true,
          youtubeMusic: false,
        }));
        if (sessionData.username) {
          setSpotifyUsername(sessionData.username);
        }
        if (sessionData.profile_image) {
          setSpotifyProfileImage(sessionData.profile_image);
        }
      } else {
        setActiveRoute('landing');
        setConnectedServices(prev => ({ ...prev, spotify: false, youtubeMusic: false }));
      }
    }
  }, [sessionData, isSessionLoading]);

  // 1. Fetch user playlists (from Redis cache or Spotify API via backend)
  const { data: serverPlaylists, isLoading: isPlaylistsLoading } = useQuery({
    queryKey: ['playlists'],
    queryFn: async () => {
      if (!sessionData?.spotify_connected) return [];
      const res = await axios.get('/api/spotify/playlists');
      return res.data;
    },
    enabled: !!sessionData?.spotify_connected && activeRoute !== 'landing',
    onError: () => {
      triggerNotification("Failed to fetch playlists from Spotify API.", "error");
    }
  });

  const playlistsList = sessionData?.spotify_connected ? (serverPlaylists || []) : [];

  // 1c. Fetch YouTube Music playlists for the youtube_to_spotify direction
  const { data: ytPlaylists, isLoading: isYtPlaylistsLoading } = useQuery({
    queryKey: ['ytPlaylists'],
    queryFn: async () => {
      const res = await axios.get('/api/youtube/playlists');
      return res.data;
    },
    enabled: !!sessionData && transferDirection === 'youtube_to_spotify',
    onError: () => {
      triggerNotification("Failed to fetch playlists from YouTube Music API.", "error");
    }
  });

  // Active playlist list based on current direction
  const activePlaylistsList = transferDirection === 'youtube_to_spotify'
    ? (sessionData?.youtube_connected ? (ytPlaylists || []) : [])
    : playlistsList;

  // 1b. Fetch tracks for the focused playlist
  // Branches on transferDirection:
  //   spotify_to_youtube → call Spotify tracks API
  //   youtube_to_spotify → call YouTube playlist items API
  //   Sandbox YT playlists (id starts with ytpl_sandbox_) are skipped — they embed tracks directly
  const isYtSandboxPlaylist = focusedPlaylist?.id?.startsWith('ytpl_sandbox_');
  const { data: focusedPlaylistTracks, isLoading: isTracksLoading } = useQuery({
    queryKey: ['playlistTracks', focusedPlaylist?.id, transferDirection],
    queryFn: async () => {
      if (!focusedPlaylist?.id) return [];
      if (transferDirection === 'youtube_to_spotify') {
        // Use embedded tracks for sandbox; live API for real YT playlists
        if (isYtSandboxPlaylist) return focusedPlaylist.tracks || [];
        const res = await axios.get(`/api/youtube/playlists/${focusedPlaylist.id}/items`);
        return res.data;
      } else {
        if (!sessionData?.spotify_connected) return [];
        const res = await axios.get(`/api/spotify/playlists/${focusedPlaylist.id}/tracks`);
        return res.data;
      }
    },
    enabled: !!focusedPlaylist?.id && (
      transferDirection === 'youtube_to_spotify'
        ? true  // always enabled for YT direction (sandbox returns immediately)
        : !!sessionData?.spotify_connected
    ),
    onError: () => {
      triggerNotification("Failed to fetch playlist tracks from API.", "error");
    }
  });

  // 2. Fetch migration history records from database
  const { data: historyList = [], refetch: refetchHistory } = useQuery({
    queryKey: ['history'],
    queryFn: async () => {
      const res = await axios.get('/api/history');
      return res.data;
    },
    enabled: !!sessionData,
  });

  // 3. Mutation: Save completed transfer reports to database
  const saveHistoryMutation = useMutation({
    mutationFn: async (record) => {
      const res = await axios.post('/api/history', record);
      return res.data;
    },
    onSuccess: (savedData) => {
      setCurrentReport(savedData);
      refetchHistory();
      triggerNotification("Migration report synchronized and saved to database.");
      setActiveRoute('report');
    },
    onError: (err) => {
      console.error(err);
      triggerNotification("Error saving migration report to database.", "error");
    }
  });

  // 4. Mutation: Apply track re-matching resolution to database
  const resolveTrackMutation = useMutation({
    mutationFn: async ({ historyId, trackTitle, selectedAlternative }) => {
      const res = await axios.put(`/api/history/${historyId}/resolve`, null, {
        params: {
          track_title: trackTitle,
          alt_title: selectedAlternative.title,
          alt_artist: selectedAlternative.artist,
          alt_album: selectedAlternative.album,
          alt_duration: selectedAlternative.duration,
          alt_confidence: selectedAlternative.confidence,
          // YouTube destination params
          youtube_playlist_id: currentReport?.youtube_playlist_id || null,
          youtube_video_id: selectedAlternative.id || null,
          // Spotify destination params
          spotify_playlist_id: currentReport?.spotify_playlist_id || null,
          spotify_track_uri: selectedAlternative.id || null,
        }
      });
      return res.data;
    },
    onSuccess: (updatedReport, variables) => {
      setCurrentReport(updatedReport);
      refetchHistory();
      triggerNotification(`Resolved: "${variables.selectedAlternative?.title || 'Track'}" has been bridge-matched in database!`);
    },
    onError: (err) => {
      console.error(err);
      triggerNotification("Error updating match in database.", "error");
    }
  });

  // ----------------- OAUTH POPUP MESSAGE LISTENER -----------------

  useEffect(() => {
    const handleOAuthMessage = (event) => {
      // Allow local origins and backend origin
      const isLocal = event.origin.includes('localhost') || event.origin.includes('127.0.0.1');
      const isBackend = API_BASE && (API_BASE.startsWith('http') ? event.origin === new URL(API_BASE).origin : false);
      if (event.origin !== window.location.origin && !isLocal && !isBackend) return;
      
      if (event.data && event.data.type === 'SPOTIFY_AUTH_SUCCESS') {
        setAuthLoading(false);
        triggerNotification("Spotify account linked successfully!");
        queryClient.invalidateQueries({ queryKey: ['session'] });
        queryClient.invalidateQueries({ queryKey: ['playlists'] });

        // Parent-side close to ensure reliable popup dismissal
        if (spotifyPopupRef.current) {
          try {
            spotifyPopupRef.current.close();
          } catch (e) {
            console.error("Failed to close Spotify popup:", e);
          }
          spotifyPopupRef.current = null;
        }

        // Auto-advance step in Onboarding Wizard
        if (activeRoute === 'onboarding' && onboardingStep === 1) {
          setOnboardingStep(2);
        }
      } else if (event.data && event.data.type === 'SPOTIFY_AUTH_ERROR') {
        setAuthLoading(false);
        triggerNotification(event.data.error || "Spotify authorization failed.", "error");

        if (spotifyPopupRef.current) {
          try {
            spotifyPopupRef.current.close();
          } catch (e) {
            console.error("Failed to close Spotify popup:", e);
          }
          spotifyPopupRef.current = null;
        }
      }
    };

    window.addEventListener('message', handleOAuthMessage);
    return () => window.removeEventListener('message', handleOAuthMessage);
  }, [activeRoute, onboardingStep, queryClient]);

  // Global keyboard shortcut to open/close Command Palette (Ctrl+K, Cmd+K, or Alt+K)
  useEffect(() => {
    const handleKeyDown = (event) => {
      if ((event.ctrlKey || event.metaKey || event.altKey) && (event.key === 'k' || event.key === 'K')) {
        event.preventDefault();
        setIsCmdPaletteOpen(prev => !prev);
      }
      if (event.key === 'Escape' || event.key === 'Esc') {
        setIsCmdPaletteOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);





  // ----------------- AUTH HANDLERS -----------------

  const connectPlatform = (platform) => {
    if (platform === 'spotify') {
      setAuthLoading(true);
      // Open popup to handle OAuth flow (Flask/FastAPI authorization route)
      const popupWidth = 600;
      const popupHeight = 750;
      const left = window.screen.width / 2 - popupWidth / 2;
      const top = window.screen.height / 2 - popupHeight / 2;
      
      const sessionToken = localStorage.getItem('playlistbridge_session');
      const authUrl = sessionToken 
        ? `${API_BASE}/api/auth/spotify?session_id=${encodeURIComponent(sessionToken)}` 
        : `${API_BASE}/api/auth/spotify`;

      spotifyPopupRef.current = window.open(
        authUrl, 
        'Spotify Authorization', 
        `width=${popupWidth},height=${popupHeight},top=${top},left=${left}`
      );
      
      // Simple watch interval to stop loading state and refresh session if closed
      const checkPopup = setInterval(() => {
        if (!spotifyPopupRef.current || spotifyPopupRef.current.closed) {
          clearInterval(checkPopup);
          setAuthLoading(false);
          // Fallback check to ensure session updates even if postMessage fails cross-origin
          queryClient.invalidateQueries({ queryKey: ['session'] });
          queryClient.invalidateQueries({ queryKey: ['playlists'] });
        }
      }, 1000);
    } else if (platform === 'youtubeMusic') {
      setAuthLoading(true);
      if (ytPollRef.current) {
        clearInterval(ytPollRef.current);
        ytPollRef.current = null;
      }
      
      axios.get('/api/auth/youtube/device-code')
        .then(res => {
          setAuthLoading(false);
          setYtDeviceCodeInfo(res.data);
          
          const deviceCode = res.data.device_code;
          ytPollRef.current = setInterval(async () => {
            try {
              const pollRes = await axios.get('/api/auth/youtube/poll', {
                params: { device_code: deviceCode }
              });
              if (pollRes.data.success) {
                clearInterval(ytPollRef.current);
                ytPollRef.current = null;
                setConnectedServices(prev => {
                  const updated = { ...prev, youtubeMusic: true };
                  localStorage.setItem('playlistbridge_connections', JSON.stringify(updated));
                  return updated;
                });
                localStorage.setItem('youtube_connected', 'true');
                setYtDeviceCodeInfo(null);
                triggerNotification("Accounts linked! Redirecting to dashboard...");
                queryClient.invalidateQueries({ queryKey: ['session'] });
              } else if (pollRes.data.status === 'pending') {
                // Do nothing, keep polling
              } else {
                clearInterval(ytPollRef.current);
                ytPollRef.current = null;
                setYtDeviceCodeInfo(null);
                triggerNotification(pollRes.data.error || "YouTube authorization failed.", "error");
              }
            } catch (pollErr) {
              console.error(pollErr);
            }
          }, 3000);
        })
        .catch(err => {
          setAuthLoading(false);
          triggerNotification("Failed to initialize YouTube Device OAuth.", "error");
          console.error(err);
        });
    }
  };

  async function disconnectServices() {
    // Set the guard FIRST so the profile-sync effect won't fire while we clear state
    isLoggingOutRef.current = true;

    // Clear DB tokens first (before clearing localStorage so the request can still fire)
    try {
      await axios.delete('/api/auth/session');
    } catch (e) {
      console.error('Session delete error:', e);
    }

    // Now clear all local state and storage
    localStorage.removeItem('playlistbridge_session');
    localStorage.removeItem('spotify_username');
    localStorage.removeItem('spotify_profile_image');
    localStorage.removeItem('youtube_connected');
    localStorage.setItem('playlistbridge_connections', JSON.stringify({ spotify: false, youtubeMusic: false }));
    setSpotifyUsername('Guest');
    setSpotifyProfileImage(null);
    setConnectedServices({ spotify: false, youtubeMusic: false, appleMusic: false, tidal: false });
    queryClient.invalidateQueries({ queryKey: ['playlists'] });
    queryClient.invalidateQueries({ queryKey: ['session'] });
    if (ytPollRef.current) {
      clearInterval(ytPollRef.current);
      ytPollRef.current = null;
    }
    setYtDeviceCodeInfo(null);
    triggerNotification("Disconnected all accounts. Reconnect to link new permissions.", "warning");

    // Release the guard after a safe delay so no stale effect can sneak in
    setTimeout(() => {
      isLoggingOutRef.current = false;
    }, 3000);
  }

  const resetHistoryData = async () => {
    try {
      await axios.delete('/api/history');
      queryClient.invalidateQueries({ queryKey: ['history'] });
      triggerNotification("Migration logs cleared successfully.", "warning");
    } catch (e) {
      console.error(e);
      triggerNotification("Failed to clear migration logs.", "error");
    }
  };

  // Automatic session cleanup on 401 Unauthorized via Axios response interceptor
  useEffect(() => {
    const interceptor = axios.interceptors.response.use(
      (response) => response,
      async (error) => {
        if (error.response?.status === 401) {
          disconnectServices();
        }
        return Promise.reject(error);
      }
    );
    
    // Clean up interceptor on unmount
    return () => {
      axios.interceptors.response.eject(interceptor);
    };
  }, []);

  // ----------------- TRANSFER MIGRATION ENGINE -----------------

  const startTransfer = async (playlist) => {
    if (activeTransfer && activeTransfer.status === 'running') {
      triggerNotification("A transfer is already in progress.", "warning");
      return;
    }

    if (!connectedServices.spotify || !connectedServices.youtubeMusic) {
      triggerNotification("Authorize Spotify and YouTube Music accounts first.", "error");
      setActiveRoute('onboarding');
      setOnboardingStep(!connectedServices.spotify ? 1 : 2);
      return;
    }

    setFocusedPlaylist(null);
    setActiveRoute('transfer');

    try {
      if (transferDirection === 'youtube_to_spotify') {
        // ── YouTube Music → Spotify ──
        triggerNotification(`Creating Spotify playlist: "${playlist.name}"...`);
        const playlistResponse = await axios.post('/api/spotify/playlists', {
          name: playlist.name,
          description: `Bridged from YouTube Music playlist '${playlist.name}' using PlaylistBridge.`
        });
        const spPlaylistId = playlistResponse.data.playlist_id;
        if (playlistResponse.data.warning) {
          triggerNotification(playlistResponse.data.warning, "warning");
        } else {
          triggerNotification(`Spotify playlist created! Fetching YouTube tracks...`);
        }

        const response = await axios.get(`/api/youtube/playlists/${playlist.id}/items`);
        const tracks = response.data;
        initializeLiveSimulation(playlist, tracks, null, spPlaylistId);
      } else {
        // ── Spotify → YouTube Music (existing) ──
        triggerNotification(`Creating YouTube Music playlist: "${playlist.name}"...`);
        const playlistResponse = await axios.post('/api/youtube/playlists', {
          name: playlist.name,
          description: `Bridged from Spotify playlist '${playlist.name}' using PlaylistBridge.`
        });
        const ytPlaylistId = playlistResponse.data.playlist_id;
        if (playlistResponse.data.warning) {
          triggerNotification(playlistResponse.data.warning, "warning");
        } else {
          triggerNotification(`Playlist created! Fetching playlist tracks...`);
        }

        const response = await axios.get(`/api/spotify/playlists/${playlist.id}/tracks`);
        const tracks = response.data;
        initializeLiveSimulation(playlist, tracks, ytPlaylistId, null);
      }
    } catch (err) {
      console.error(err);
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail || '';

      if (status === 403 && detail.includes('REAUTH_REQUIRED')) {
        // Spotify token lacks write scopes — user must re-authenticate
        triggerNotification(
          "Spotify needs write permission. Go to Connected Hubs → Disconnect → Reconnect Spotify.",
          "error"
        );
        setActiveRoute('dashboard');
        setActiveTab('services');
      } else {
        triggerNotification("Error initiating transfer. Please check connection and channel settings.", "error");
        setActiveRoute('dashboard');
      }
    }

  };

  const initializeLiveSimulation = (playlist, tracks, ytPlaylistId, spPlaylistId = null) => {
    const simulationTracks = tracks.map(t => ({
      ...t,
      status: t.status === 'matched' ? 'pending' : t.status
    }));

    const session = {
      playlistId: playlist.id,
      playlistName: playlist.name,
      playlistArtwork: playlist.artwork,
      totalTracks: simulationTracks.length,
      currentTrackIndex: 0,
      currentTrack: null,
      status: 'running',
      matchedCount: 0,
      failedCount: 0,
      elapsedTime: 0,
      speed: 12,
      logs: [],
      tracks: simulationTracks,
      ytPlaylistId: ytPlaylistId || null,
      spPlaylistId: spPlaylistId || null,
    };

    activeTransferRef.current = session;
    setActiveTransfer(session);

    // Elapsed timer
    transferTimerRef.current = setInterval(() => {
      setActiveTransfer(prev => {
        if (!prev || prev.status !== 'running') return prev;
        return { ...prev, elapsedTime: prev.elapsedTime + 1 };
      });
    }, 1000);

    const executeMatching = async (idx) => {
      if (idx >= simulationTracks.length) {
        completeSimulation(ytPlaylistId, spPlaylistId);
        return;
      }

      // Check if session has been cancelled or cleared
      if (!activeTransferRef.current) return;

      // If paused, wait 500ms and re-check
      if (activeTransferRef.current.status === 'paused') {
        transferIntervalRef.current = setTimeout(() => executeMatching(idx), 500);
        return;
      }

      const track = simulationTracks[idx];

      try {
        // Branch: call the correct match endpoint based on direction
        const matchEndpoint = spPlaylistId
          ? '/api/spotify/match-track'
          : '/api/youtube/match-track';
        const destPlaylistId = spPlaylistId || ytPlaylistId;

        const response = await axios.post(matchEndpoint, {
          playlist_id: destPlaylistId,
          title: track.title,
          artist: track.artist,
          album: track.album,
          duration: track.duration
        });

        const matchResult = response.data;
        if (!activeTransferRef.current) return;

        let logText = '';
        let matchInc = 0;
        let failInc = 0;

        if (matchResult.status === 'failed') {
          logText = `⚠️ FAILED: ${track.title} - Match Confidence ${matchResult.confidence}% (${matchResult.reason})`;
          failInc = 1;
        } else {
          logText = `✅ MATCHED: ${track.title} by ${track.artist} - Match Confidence ${matchResult.confidence}%`;
          matchInc = 1;
        }

        setActiveTransfer(prev => {
          if (!prev) return prev;
          const updatedTracks = [...prev.tracks];
          if (matchResult.status === 'failed') {
            updatedTracks[idx] = { 
              ...track, 
              status: 'failed', 
              confidence: matchResult.confidence, 
              reason: matchResult.reason,
              alternatives: matchResult.alternatives 
            };
          } else {
            updatedTracks[idx] = { 
              ...track, 
              status: 'matched', 
              confidence: matchResult.confidence,
              youtube_video_id: matchResult.youtube_video_id,
              spotify_track_id: matchResult.spotify_track_id
            };
          }
          return {
            ...prev,
            currentTrackIndex: idx + 1,
            currentTrack: track,
            matchedCount: prev.matchedCount + matchInc,
            failedCount: prev.failedCount + failInc,
            tracks: updatedTracks,
            logs: [logText, ...prev.logs].slice(0, 30)
          };
        });

      } catch (err) {
        console.error("Match error:", err);
        if (!activeTransferRef.current) return;
        
        setActiveTransfer(prev => {
          if (!prev) return prev;
          const updatedTracks = [...prev.tracks];
          updatedTracks[idx] = { ...track, status: 'failed', confidence: 0, reason: 'METADATA MISMATCH' };
          return {
            ...prev,
            currentTrackIndex: idx + 1,
            currentTrack: track,
            failedCount: prev.failedCount + 1,
            tracks: updatedTracks,
            logs: [`⚠️ FAILED: ${track.title} - Request Error`, ...prev.logs].slice(0, 30)
          };
        });
      }

      // Schedule next match step after a small delay to simulate real-time processing
      transferIntervalRef.current = setTimeout(() => {
        executeMatching(idx + 1);
      }, 500);
    };

    executeMatching(0);
  };

  const togglePauseTransfer = () => {
    setActiveTransfer(prev => {
      if (!prev) return prev;
      const nextStatus = prev.status === 'running' ? 'paused' : 'running';
      triggerNotification(nextStatus === 'paused' ? 'Sync paused.' : 'Sync resumed.', 'warning');
      return { ...prev, status: nextStatus };
    });
  };

  const cancelTransfer = () => {
    clearTimeout(transferIntervalRef.current);
    clearInterval(transferTimerRef.current);
    setActiveTransfer(null);
    triggerNotification("Migration cancelled.", "error");
    setActiveRoute('dashboard');
  };

  const completeSimulation = (ytPlaylistId, spPlaylistId = null) => {
    clearTimeout(transferIntervalRef.current);
    clearInterval(transferTimerRef.current);
 
    const prev = activeTransferRef.current;
    if (prev) {
      const accuracy = prev.totalTracks > 0 ? Math.round((prev.matchedCount / prev.totalTracks) * 100) : 100;
      const minutes = Math.floor(prev.elapsedTime / 60);
      const seconds = prev.elapsedTime % 60;
      const durationStr = `${minutes > 0 ? `${minutes}m ` : ''}${seconds}s`;
 
      const historyRecord = {
        id: `hist_${Date.now()}`,
        playlist_id: prev.playlistId,
        playlist_name: prev.playlistName,
        playlist_artwork: prev.playlistArtwork,
        source: spPlaylistId ? 'YouTube Music' : 'Spotify',
        destination: spPlaylistId ? 'Spotify' : 'YouTube Music',
        total_tracks: prev.totalTracks,
        matched_tracks_count: prev.matchedCount,
        failed_tracks_count: prev.failedCount,
        accuracy: accuracy,
        duration: durationStr,
        date: 'Just now',
        status: 'Completed',
        youtube_playlist_id: ytPlaylistId || null,
        spotify_playlist_id: spPlaylistId || null,
        tracks: prev.tracks.map(t => ({
          title: t.title,
          artist: t.artist,
          album: t.album,
          duration: t.duration,
          status: t.status,
          confidence: t.confidence,
          reason: t.reason
        }))
      };
 
      saveHistoryMutation.mutate(historyRecord);
    }
    setActiveTransfer(null);
  };

  // Resolve matching callback
  const handleResolveMatch = (trackId, selectedAlternative) => {
    if (!currentReport) return;
    
    // Find track title
    const failedTrack = currentReport.tracks.find(t => t.id === trackId || t.title === trackId);
    if (!failedTrack) return;

    resolveTrackMutation.mutate({
      historyId: currentReport.id,
      trackTitle: failedTrack.title,
      selectedAlternative
    });
  };

  const duplicateTransfer = (hist) => {
    const pl = playlistsList.find(p => p.id === hist.playlist_id);
    if (pl) {
      startTransfer(pl);
    } else {
      // Rerun directly using historic schema
      const plWrapper = {
        id: hist.playlist_id,
        name: hist.playlist_name,
        artwork: hist.playlist_artwork,
        tracks: hist.tracks
      };
      startTransfer(plWrapper);
    }
  };

  const retryFailedOnly = (hist) => {
    const failedTracks = hist.tracks.filter(t => t.status === 'failed');
    if (failedTracks.length === 0) {
      triggerNotification("No failed tracks to retry.", "warning");
      return;
    }

    const retryPlaylist = {
      id: hist.playlist_id,
      name: `${hist.playlist_name} (Failed Retry)`,
      artwork: hist.playlist_artwork,
      tracks: failedTracks
    };

    triggerNotification(`Retrying ${failedTracks.length} failed songs...`);
    startTransfer(retryPlaylist);
  };

  const navigateTo = (route, playlistSelectId = null) => {
    if ((route === 'dashboard' || route === 'history' || route === 'transfer' || route === 'report') && !sessionData?.spotify_connected) {
      setActiveRoute('onboarding');
      setOnboardingStep(1);
      triggerNotification("Please connect Spotify first.", "warning");
      return;
    }
    setActiveRoute(route);
    if (route === 'dashboard') {
      setActiveTab('home');
      if (playlistSelectId) {
        const pl = playlistsList.find(p => p.id === playlistSelectId);
        if (pl) {
          setFocusedPlaylist(pl);
        }
      }
    } else if (route === 'history') {
      setActiveTab('history');
      setActiveRoute('dashboard');
    }
  };

  // UI calculations
  const filteredPlaylists = activePlaylistsList.filter(pl => 
    pl.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    pl.genre.toLowerCase().includes(searchQuery.toLowerCase())
  );


  const totalPlaylistsTransferred = historyList.length;
  const totalSongsMigrated = historyList.reduce((acc, curr) => acc + curr.matched_tracks_count, 0);
  const averageSuccessRate = historyList.length > 0
    ? Math.round(historyList.reduce((acc, curr) => acc + curr.accuracy, 0) / historyList.length * 10) / 10
    : 0;
  const totalHoursSaved = Math.round(totalSongsMigrated * 0.5 * 10) / 10;

  return (
    <div className="min-h-screen text-on-surface bg-background flex flex-col">
      
      {/* Toast notifications */}
      {notification && (
        <div className={`fixed top-24 right-6 z-[110] max-w-sm glass-card px-5 py-4 rounded-xl flex items-center gap-3 border shadow-2xl animate-in slide-in-from-right-4 duration-300 ${
          notification.type === 'error' 
            ? 'border-error/40 bg-error-container/15 text-error' 
            : notification.type === 'warning' 
            ? 'border-yellow-500/40 bg-yellow-500/10 text-yellow-500' 
            : 'border-primary/40 bg-primary/10 text-primary'
        }`}>
          <span className="material-symbols-outlined">
            {notification.type === 'error' ? 'error' : notification.type === 'warning' ? 'warning' : 'check_circle'}
          </span>
          <p className="font-body-sm font-semibold">{notification.message}</p>
        </div>
      )}

      {/* Cmd+K Palette */}
      {isCmdPaletteOpen && (
        <CommandPalette 
          isOpen={isCmdPaletteOpen}
          onClose={() => setIsCmdPaletteOpen(false)}
          onNavigate={navigateTo}
          playlists={playlistsList}
          onResetHistory={resetHistoryData}
          onDisconnectServices={disconnectServices}
          connectedServices={connectedServices}
        />
      )}

      {/* Manual Matching resolution modal */}
      {selectedFailedTrack && (
        <ManualMatchModal 
          isOpen={!!selectedFailedTrack}
          onClose={() => setSelectedFailedTrack(null)}
          track={selectedFailedTrack}
          onResolve={handleResolveMatch}
          platform={currentReport?.destination}
        />
      )}

      {/* Global YouTube Music authorization device-code modal */}
      {ytDeviceCodeInfo && activeRoute !== 'onboarding' && (
        <div className="fixed inset-0 z-[100] bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-surface-container-highest border border-outline-variant/60 rounded-2xl p-6 shadow-2xl animate-in fade-in zoom-in-95 duration-200">
            {ytDeviceCodeInfo.sandbox ? (
              <>
                <h3 className="font-sans text-lg font-bold text-white mb-2">Developer Sandbox Mode</h3>
                <p className="font-sans text-xs text-on-surface-variant mb-6 leading-relaxed">
                  No YouTube Music API credentials found. You can link a sandbox mock account to run locally.
                </p>
                <div className="flex flex-col gap-3">
                  <a 
                    href={ytDeviceCodeInfo.verification_url} 
                    target="_blank" 
                    rel="noreferrer"
                    className="w-full py-3.5 bg-[#ffb4a8] text-[#561e18] text-center rounded-xl font-bold text-xs hover:opacity-90 transition-opacity flex items-center justify-center gap-1.5"
                  >
                    <span>Authorize Sandbox Mock Account</span>
                    <span className="material-symbols-outlined text-sm">open_in_new</span>
                  </a>
                  <button 
                    onClick={() => {
                      if (ytPollRef.current) {
                        clearInterval(ytPollRef.current);
                        ytPollRef.current = null;
                      }
                      setYtDeviceCodeInfo(null);
                    }}
                    className="w-full py-3 border border-outline-variant text-on-surface text-center rounded-xl font-semibold text-xs hover:bg-surface-container-high transition-colors"
                  >
                    Cancel
                  </button>
                </div>
              </>
            ) : (
              <>
                <h3 className="font-sans text-lg font-bold text-white mb-2">Device Authorization Required</h3>
                <p className="font-sans text-xs text-on-surface-variant mb-4 leading-relaxed">
                  To sync playlists, authorize PlaylistBridge on Google. Visit the URL below and enter this activation code:
                </p>
                
                <div className="flex flex-col items-center justify-center bg-surface-container-low border border-outline-variant/30 rounded-xl p-5 mb-6">
                  <span className="font-mono text-3xl font-black text-primary tracking-widest">{ytDeviceCodeInfo.user_code}</span>
                  <span className="font-mono text-[9px] uppercase tracking-wider text-on-surface-variant/40 mt-1">Activation Code</span>
                  <button
                    onClick={() => {
                      navigator.clipboard.writeText(ytDeviceCodeInfo.user_code);
                      triggerNotification("Activation code copied to clipboard!");
                    }}
                    className="mt-2 text-[10px] font-sans font-semibold text-primary/80 hover:text-primary transition-colors flex items-center gap-1"
                    title="Copy code to clipboard"
                  >
                    <span className="material-symbols-outlined text-[12px]">content_copy</span>
                    <span>Copy Code</span>
                  </button>
                </div>

                <div className="flex flex-col gap-3">
                  <a 
                    href={ytDeviceCodeInfo.verification_url} 
                    target="_blank" 
                    rel="noreferrer"
                    className="w-full py-3.5 bg-[#ff0000] text-white text-center rounded-xl font-bold text-xs hover:brightness-115 transition-all flex items-center justify-center gap-1.5"
                  >
                    <span>Go to Google Verification Page</span>
                    <span className="material-symbols-outlined text-sm">open_in_new</span>
                  </a>
                  <div className="flex items-center justify-center gap-2 text-on-surface-variant/75 text-[10px] font-mono py-2">
                    <span className="w-3.5 h-3.5 border border-primary border-t-transparent rounded-full animate-spin"></span>
                    <span>Waiting for Google authentication code...</span>
                  </div>
                  <button 
                    onClick={() => {
                      if (ytPollRef.current) {
                        clearInterval(ytPollRef.current);
                        ytPollRef.current = null;
                      }
                      setYtDeviceCodeInfo(null);
                    }}
                    className="w-full py-3 border border-outline-variant text-on-surface text-center rounded-xl font-semibold text-xs hover:bg-surface-container-high transition-colors"
                  >
                    Cancel
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Header bar */}
      <nav className="fixed top-0 w-full z-50 bg-background/70 backdrop-blur-md border-b border-outline-variant">
        <div className="flex justify-between items-center px-6 py-4 max-w-container-max mx-auto">
          <div 
            onClick={() => setActiveRoute('landing')} 
            className="font-headline-md text-headline-md font-bold text-primary cursor-pointer hover:opacity-85 transition-opacity"
          >
            PlaylistBridge
          </div>
          
          <div className="hidden md:flex gap-stack-lg items-center">
            {activeRoute === 'landing' ? (
              <>
                <a className="font-body-sm text-body-sm text-on-surface-variant hover:text-on-surface transition-opacity" href="#features">Features</a>
                <a className="font-body-sm text-body-sm text-on-surface-variant hover:text-on-surface transition-opacity" href="#faq">FAQ</a>
                <div className="flex gap-stack-md ml-4">
                  {sessionData?.spotify_connected ? (
                    <button 
                      onClick={() => navigateTo('dashboard')} 
                      className="px-6 py-2 bg-primary text-on-primary font-body-sm text-body-sm font-bold rounded hover:opacity-80 transition-all duration-200"
                    >
                      Go to Dashboard
                    </button>
                  ) : (
                    <button 
                      onClick={() => { setOnboardingStep(1); setActiveRoute('onboarding'); }} 
                      className="px-6 py-2 bg-primary text-on-primary font-body-sm text-body-sm font-bold rounded hover:opacity-80 transition-all duration-200"
                    >
                      Get Started
                    </button>
                  )}
                </div>
              </>
            ) : (
              <div className="flex items-center gap-6">
                <div className="flex items-center gap-2">
                  <div className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[10px] font-mono border ${
                    connectedServices.spotify 
                      ? 'bg-primary/10 border-primary/20 text-primary' 
                      : 'bg-surface-container-high border-outline-variant text-on-surface-variant/40'
                  }`}>
                    <span className="w-1.5 h-1.5 rounded-full bg-current"></span>
                    Spotify
                  </div>
                  <div className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[10px] font-mono border ${
                    connectedServices.youtubeMusic 
                      ? 'bg-secondary/15 border-secondary/20 text-[#ffb4a8]' 
                      : 'bg-surface-container-high border-outline-variant text-on-surface-variant/40'
                  }`}>
                    <span className="w-1.5 h-1.5 rounded-full bg-current"></span>
                    YouTube Music
                  </div>
                </div>

                <div className="h-6 w-[1px] bg-outline-variant"></div>
                
                <button 
                  onClick={() => setIsCmdPaletteOpen(true)}
                  className="flex items-center gap-2 bg-surface-container-high px-4 py-2 rounded-full border border-outline-variant text-on-surface-variant hover:border-primary/50 transition-colors"
                >
                  <span className="material-symbols-outlined text-[18px]">search</span>
                  <span className="text-[11px] font-mono uppercase tracking-wider">{isMac ? '⌘K to search' : 'Ctrl+K / Alt+K to search'}</span>
                </button>
              </div>
            )}
          </div>
          
          <button 
            onClick={() => setIsCmdPaletteOpen(true)} 
            className="md:hidden text-primary p-2 border border-outline-variant rounded-lg"
          >
            <span className="material-symbols-outlined">menu</span>
          </button>
        </div>
      </nav>

      {/* Pages Router */}
      <div className="flex-grow pt-20">

        {/* 1. LANDING PAGE VIEW */}
        {activeRoute === 'landing' && (
          <div className="flex flex-col">
            <section className="relative overflow-hidden pt-20 pb-28 px-6 md:px-gutter">
              <div className="absolute top-0 right-0 w-[500px] h-[500px] bg-primary/5 blur-[120px] rounded-full pointer-events-none"></div>
              <div className="absolute bottom-0 left-0 w-[400px] h-[400px] bg-secondary/5 blur-[100px] rounded-full pointer-events-none"></div>

              <div className="max-w-container-max mx-auto flex flex-col items-center text-center">
                <div className="inline-block px-3 py-1 mb-6 bg-surface-container-highest/60 border border-outline-variant rounded-full">
                  <span className="font-mono text-[10px] text-primary uppercase tracking-widest font-semibold">Engine v1.0 Live</span>
                </div>
                
                <h1 className="font-sans text-4xl md:text-6xl font-bold tracking-tight text-white max-w-4xl leading-[1.15] mb-6">
                  Bridge Your Playlists <br />
                  <span className="bg-gradient-to-r from-primary to-[#ffb4a8] bg-clip-text text-transparent">
                    Without Losing a Beat
                  </span>
                </h1>
                
                <p className="font-sans text-base md:text-lg text-on-surface-variant max-w-2xl mb-10 leading-relaxed">
                  Seamlessly transfer your music collections between Spotify and YouTube Music. We preserve track sequences, match metadata accurately, and resolve gaps automatically.
                </p>
                
                <div className="flex flex-col sm:flex-row gap-4 mb-20 w-full sm:w-auto">
                  {sessionData?.spotify_connected ? (
                    <button 
                      onClick={() => navigateTo('dashboard')}
                      className="px-10 py-4 bg-primary text-on-primary font-bold rounded-xl hover:opacity-90 active:scale-95 transition-all shadow-xl shadow-primary/10 flex items-center justify-center gap-2"
                    >
                      <span>Go to Dashboard</span>
                      <span className="material-symbols-outlined">dashboard</span>
                    </button>
                  ) : (
                    <button 
                      onClick={() => { setOnboardingStep(1); setActiveRoute('onboarding'); }}
                      className="px-10 py-4 bg-primary text-on-primary font-bold rounded-xl hover:opacity-90 active:scale-95 transition-all shadow-xl shadow-primary/10 flex items-center justify-center gap-2"
                    >
                      <span>Start Onboarding</span>
                      <span className="material-symbols-outlined">arrow_forward</span>
                    </button>
                  )}
                </div>

                {/* Bento Hero mockup Visual */}
                <div className="w-full max-w-5xl relative group px-4">
                  <div className="absolute inset-0 bg-primary/5 blur-[80px] rounded-full pointer-events-none"></div>
                  <div className="glass-card rounded-2xl p-6 md:p-8 grid grid-cols-1 md:grid-cols-12 gap-8 relative z-10 border border-outline-variant/60">
                    <div className="md:col-span-4 bg-surface-container-low/80 p-6 rounded-xl border border-outline-variant flex flex-col gap-4 glow-green text-left">
                      <div className="flex items-center gap-3">
                        <span className="material-symbols-outlined text-primary text-2xl animate-pulse" style={{ fontVariationSettings: "'FILL' 1" }}>album</span>
                        <span className="font-mono text-xs text-on-surface-variant uppercase tracking-wider">Spotify Node</span>
                      </div>
                      <div className="space-y-3 mt-2">
                        <div className="h-10 bg-surface-container-highest/70 border border-outline-variant/30 rounded-lg w-full flex items-center px-4 justify-between">
                          <span className="text-xs font-semibold">Kajra Re</span>
                          <span className="text-[10px] font-mono text-primary bg-primary/10 px-1.5 py-0.5 rounded">98%</span>
                        </div>
                        <div className="h-10 bg-surface-container-highest/70 border border-outline-variant/30 rounded-lg w-11/12 flex items-center px-4 justify-between opacity-80">
                          <span className="text-xs font-semibold">Beedi</span>
                          <span className="text-[10px] font-mono text-primary bg-primary/10 px-1.5 py-0.5 rounded">99%</span>
                        </div>
                      </div>
                    </div>

                    <div className="md:col-span-4 flex flex-col justify-center items-center py-6">
                      <div className="relative w-full h-[4px] bg-outline-variant/40 rounded-full overflow-hidden flex items-center">
                        <div className="absolute inset-y-0 left-0 bg-gradient-to-r from-primary via-white to-secondary w-full animate-shimmer" style={{ transform: 'translateX(-100%)', animationDuration: '2s' }}></div>
                        <div className="absolute inset-y-0 right-0 bg-gradient-to-l from-secondary via-white to-primary w-full animate-shimmer" style={{ transform: 'translateX(100%)', animationOffset: '1s', animationDuration: '2s' }}></div>
                      </div>
                      <div className="flex items-center gap-1.5 mt-4">
                        <span className="material-symbols-outlined text-xs text-primary animate-pulse">swap_horiz</span>
                        <span className="font-mono text-[9px] text-on-surface-variant uppercase tracking-widest font-bold">Bi-Directional Bridge Sync</span>
                      </div>
                    </div>

                    <div className="md:col-span-4 bg-surface-container-low/80 p-6 rounded-xl border border-outline-variant flex flex-col gap-4 glow-red text-left">
                      <div className="flex items-center gap-3">
                        <span className="material-symbols-outlined text-secondary text-2xl animate-pulse" style={{ fontVariationSettings: "'FILL' 1" }}>play_circle</span>
                        <span className="font-mono text-xs text-on-surface-variant uppercase tracking-wider">YT Music Node</span>
                      </div>
                      <div className="space-y-3 mt-2">
                        <div className="h-10 bg-surface-container-highest/40 border border-outline-variant/20 rounded-lg w-full flex items-center px-4 justify-between">
                          <span className="text-xs font-semibold">Beedi</span>
                          <span className="text-[10px] font-mono text-secondary bg-secondary/15 px-1.5 py-0.5 rounded">Sync Complete</span>
                        </div>
                        <div className="h-10 bg-surface-container-highest/20 border border-dashed border-outline-variant/30 rounded-lg w-full flex items-center px-4">
                          <span className="text-xs font-mono text-on-surface-variant/30">Queue pending</span>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </section>

            {/* Features section */}
            <section id="features" className="py-24 px-6 md:px-gutter bg-surface-container-lowest border-y border-outline-variant/40">
              <div className="max-w-container-max mx-auto">
                <div className="text-center mb-16 max-w-2xl mx-auto">
                  <span className="font-mono text-xs text-primary uppercase tracking-widest font-semibold">ENGINEERING EXCELLENCE</span>
                  <h2 className="font-sans text-3xl font-bold tracking-tight text-white mt-3">Curated for Curators</h2>
                </div>
                
                <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
                  <div className="glass-card p-8 rounded-2xl hover:border-primary/50 transition-all duration-300 group">
                    <div className="w-12 h-12 bg-primary/10 rounded-xl flex items-center justify-center mb-6 group-hover:scale-110 transition-transform">
                      <span className="material-symbols-outlined text-primary text-2xl">analytics</span>
                    </div>
                    <h3 className="font-sans text-lg font-bold text-white mb-3">Smart Match Engine</h3>
                    <p className="font-sans text-sm text-on-surface-variant leading-relaxed">
                      Cross-references artist catalogs, exact album releases, durations, and audio fingerprints to secure 99.8% match confidence.
                    </p>
                  </div>

                  <div className="glass-card p-8 rounded-2xl hover:border-primary/50 transition-all duration-300 group">
                    <div className="w-12 h-12 bg-primary/10 rounded-xl flex items-center justify-center mb-6 group-hover:scale-110 transition-transform">
                      <span className="material-symbols-outlined text-primary text-2xl">sync_alt</span>
                    </div>
                    <h3 className="font-sans text-lg font-bold text-white mb-3">Conflict Resolution</h3>
                    <p className="font-sans text-sm text-on-surface-variant leading-relaxed">
                      If the engine is unsure, it flags the song in the transfer report. Re-match alternatives manually in 3 seconds directly on the card.
                    </p>
                  </div>

                  <div className="glass-card p-8 rounded-2xl hover:border-primary/50 transition-all duration-300 group">
                    <div className="w-12 h-12 bg-primary/10 rounded-xl flex items-center justify-center mb-6 group-hover:scale-110 transition-transform">
                      <span className="material-symbols-outlined text-primary text-2xl">encrypted</span>
                    </div>
                    <h3 className="font-sans text-lg font-bold text-white mb-3">Secure OAuth Access</h3>
                    <p className="font-sans text-sm text-on-surface-variant leading-relaxed">
                      We never ask for passwords. Accounts connect securely using official OAuth access tokens that expire after session transfer.
                    </p>
                  </div>
                </div>
              </div>
            </section>

            {/* Accordion FAQs */}
            <section id="faq" className="py-24 px-6 md:px-gutter">
              <div className="max-w-3xl mx-auto">
                <h2 className="font-sans text-3xl font-bold tracking-tight text-white mb-10 text-center">Frequently Asked Questions</h2>
                <div className="space-y-4">
                  {mockFaqs.map((faq, index) => (
                    <details key={index} className="glass-card rounded-xl p-6 group cursor-pointer" open={index === 0}>
                      <summary className="list-none flex justify-between items-center font-sans text-sm font-semibold text-white">
                        {faq.q}
                        <span className="material-symbols-outlined group-open:rotate-180 transition-transform text-on-surface-variant" style={{ fontVariationSettings: "'wght' 300" }}>expand_more</span>
                      </summary>
                      <p className="mt-4 font-sans text-xs text-on-surface-variant leading-relaxed pr-6">
                        {faq.a}
                      </p>
                    </details>
                  ))}
                </div>
              </div>
            </section>
          </div>
        )}

        {/* 2. ONBOARDING WIZARD VIEW */}
        {activeRoute === 'onboarding' && (
          <main className="flex-grow flex flex-col items-center justify-center px-6 md:px-8 py-12 max-w-container-max mx-auto">
            <div className="max-w-3xl w-full">
              <div className="w-full mb-10">
                <div className="flex justify-between mb-3 font-mono text-[10px] uppercase tracking-wider">
                  <span className="text-primary font-bold">
                    Step {onboardingStep}: {['Source Account', 'Target Destination', 'Choose Content', 'Initialize Bridge'][onboardingStep - 1]}
                  </span>
                  <span className="text-on-surface-variant/50">{onboardingStep} of 4</span>
                </div>
                <div className="h-1 w-full bg-surface-container-high rounded-full overflow-hidden">
                  <div className="h-full bg-primary transition-all duration-500" style={{ width: `${onboardingStep * 25}%` }}></div>
                </div>
              </div>

              <div className="glass-card rounded-2xl p-8 md:p-12 min-h-[460px] flex flex-col justify-center border-outline-variant/60">
                {onboardingStep === 1 && (
                  <div className="flex flex-col items-center text-center animate-in fade-in slide-in-from-bottom-4 duration-300">
                    <div className="mb-6 p-5 bg-[#1db954]/10 rounded-full border border-[#1db954]/20 glow-green">
                      <svg viewBox="0 0 24 24" className="w-16 h-16 text-[#1db954]" fill="currentColor">
                        <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.511 17.306c-.221.362-.689.479-1.051.258-2.884-1.762-6.516-2.161-10.793-1.183-.414.095-.828-.163-.923-.578-.095-.414.163-.828.578-.923 4.69-1.071 8.687-.621 11.931 1.375.362.221.479.689.258 1.051zm1.471-3.255c-.278.452-.868.599-1.32.321-3.3-2.029-8.331-2.617-12.233-1.433-.51.155-1.042-.134-1.197-.644-.155-.51.134-1.042.644-1.197 4.453-1.352 10.003-.687 13.784 1.636.452.278.599.868.322 1.32zm.116-3.414C15.19 8.243 8.704 8.028 4.931 9.174c-.604.183-1.24-.162-1.423-.766-.183-.604.162-1.24.766-1.423 4.317-1.31 11.488-1.06 16.079 1.666.544.323.723 1.026.4 1.57-.323.544-1.026.723-1.57.4z"/>
                      </svg>
                    </div>
                    <h2 className="font-sans text-2xl md:text-3xl font-bold text-white mb-3">Connect Source Library</h2>
                    <p className="font-sans text-sm text-on-surface-variant max-w-md mb-8">
                      Authorize access to your Spotify account. PlaylistBridge will fetch your public and private playlist configurations.
                    </p>
                    <button 
                      disabled={authLoading}
                      onClick={() => connectPlatform('spotify')}
                      className="group flex items-center gap-3 bg-[#1db954] text-white px-8 py-3.5 rounded-xl font-bold hover:brightness-110 transition-all active:scale-95"
                    >
                      {authLoading ? (
                        <span className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                      ) : (
                        <>
                          <span>Connect Spotify API</span>
                          <span className="material-symbols-outlined group-hover:translate-x-1 transition-transform">arrow_forward</span>
                        </>
                      )}
                    </button>
                    <p className="mt-6 font-mono text-[9px] text-on-surface-variant/40">Secure OAuth2 popup handshake.</p>
                  </div>
                )}

                {onboardingStep === 2 && (
                  <div className="flex flex-col items-center text-center animate-in fade-in slide-in-from-bottom-4 duration-300 w-full">
                    <div className="mb-6 p-5 bg-[#ff0000]/10 rounded-full border border-[#ff0000]/20 glow-red">
                      <svg viewBox="0 0 24 24" className="w-16 h-16 text-[#ff0000]" fill="currentColor">
                        <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
                      </svg>
                    </div>
                    
                    {!ytDeviceCodeInfo ? (
                      <>
                        <h2 className="font-sans text-2xl md:text-3xl font-bold text-white mb-3">Link Target Destination</h2>
                        <p className="font-sans text-sm text-on-surface-variant max-w-md mb-8">
                          Authorize access to your YouTube Music repository to sync matched music tracks.
                        </p>
                        <div className="flex gap-4">
                          <button onClick={() => setOnboardingStep(1)} className="px-6 py-3.5 border border-outline-variant text-on-surface font-semibold rounded-xl hover:bg-surface-container-high transition-colors">
                            Back
                          </button>
                          <button 
                            disabled={authLoading}
                            onClick={() => connectPlatform('youtubeMusic')}
                            className="group flex items-center gap-3 bg-[#ff0000] text-white px-8 py-3.5 rounded-xl font-bold hover:brightness-110 transition-all active:scale-95"
                          >
                            {authLoading ? (
                              <span className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                            ) : (
                              <>
                                <span>Connect YouTube Music</span>
                                <span className="material-symbols-outlined group-hover:translate-x-1 transition-transform">arrow_forward</span>
                              </>
                            )}
                          </button>
                        </div>
                      </>
                    ) : (
                      <div className="w-full max-w-md bg-surface-container-highest/40 border border-outline-variant/60 rounded-2xl p-6 text-left animate-in fade-in duration-300">
                        {ytDeviceCodeInfo.sandbox ? (
                          <>
                            <h3 className="font-sans text-lg font-bold text-white mb-2">Developer Sandbox Mode</h3>
                            <p className="font-sans text-xs text-on-surface-variant mb-6">
                              No client credentials found in your environment. Authorize a mock YouTube account to run locally.
                            </p>
                            <div className="flex flex-col gap-3">
                              <a 
                                href={ytDeviceCodeInfo.verification_url} 
                                target="_blank" 
                                rel="noreferrer"
                                className="w-full py-3 bg-[#ffb4a8] text-[#561e18] text-center rounded-xl font-bold text-xs hover:opacity-90 transition-opacity"
                              >
                                Authorize Sandbox Mock Account
                              </a>
                              <button 
                                onClick={() => {
                                  if (ytPollRef.current) {
                                    clearInterval(ytPollRef.current);
                                    ytPollRef.current = null;
                                  }
                                  setYtDeviceCodeInfo(null);
                                }}
                                className="w-full py-3 border border-outline-variant text-on-surface text-center rounded-xl font-semibold text-xs hover:bg-surface-container-high transition-colors"
                              >
                                Cancel
                              </button>
                            </div>
                          </>
                        ) : (
                          <>
                            <h3 className="font-sans text-lg font-bold text-white mb-2">Device Authorization Required</h3>
                            <p className="font-sans text-xs text-on-surface-variant mb-4">
                              To sync playlists, authorize PlaylistBridge on Google. Visit the URL below and enter this activation code:
                            </p>
                            
                            <div className="flex flex-col items-center justify-center bg-surface-container-low border border-outline-variant/30 rounded-xl p-4 mb-6">
                              <span className="font-mono text-2xl font-black text-primary tracking-widest">{ytDeviceCodeInfo.user_code}</span>
                              <span className="font-mono text-[9px] uppercase tracking-wider text-on-surface-variant/40 mt-1">Activation Code</span>
                              <button
                                onClick={() => {
                                  navigator.clipboard.writeText(ytDeviceCodeInfo.user_code);
                                  triggerNotification("Activation code copied to clipboard!");
                                }}
                                className="mt-2 text-[10px] font-sans font-semibold text-primary/80 hover:text-primary transition-colors flex items-center gap-1"
                                title="Copy code to clipboard"
                              >
                                <span className="material-symbols-outlined text-[12px]">content_copy</span>
                                <span>Copy Code</span>
                              </button>
                            </div>

                            <div className="flex flex-col gap-3">
                              <a 
                                href={ytDeviceCodeInfo.verification_url} 
                                target="_blank" 
                                rel="noreferrer"
                                className="w-full py-3 bg-[#ff0000] text-white text-center rounded-xl font-bold text-xs hover:brightness-115 transition-all flex items-center justify-center gap-1.5"
                              >
                                <span>Go to Google Verification Page</span>
                                <span className="material-symbols-outlined text-sm">open_in_new</span>
                              </a>
                              <div className="flex items-center justify-center gap-2 text-on-surface-variant/75 text-[10px] font-mono py-1.5">
                                <span className="w-3.5 h-3.5 border border-primary border-t-transparent rounded-full animate-spin"></span>
                                <span>Waiting for Google authentication code confirmation...</span>
                              </div>
                              <button 
                                onClick={() => {
                                  if (ytPollRef.current) {
                                    clearInterval(ytPollRef.current);
                                    ytPollRef.current = null;
                                  }
                                  setYtDeviceCodeInfo(null);
                                }}
                                className="w-full py-3 border border-outline-variant text-on-surface text-center rounded-xl font-semibold text-xs hover:bg-surface-container-high transition-colors"
                              >
                                Cancel Flow
                              </button>
                            </div>
                          </>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {onboardingStep === 3 && (
                  <div className="flex flex-col h-full animate-in fade-in duration-300">
                    <div className="text-center mb-6">
                      <h2 className="font-sans text-xl md:text-2xl font-bold text-white">Select Content to Bridge</h2>
                      <p className="font-sans text-xs text-on-surface-variant mt-1">Choose the Spotify playlists you wish to migrate.</p>
                    </div>

                    <div className="grid grid-cols-2 md:grid-cols-3 gap-4 max-h-[260px] overflow-y-auto pr-2 custom-scrollbar my-4">
                      {playlistsList.map((pl) => {
                        const isSelected = onboardingSelectedIds.includes(pl.id);
                        return (
                          <div 
                            key={pl.id}
                            onClick={() => {
                              setOnboardingSelectedIds(prev => 
                                isSelected ? prev.filter(id => id !== pl.id) : [...prev, pl.id]
                              );
                            }}
                            className={`group cursor-pointer rounded-xl overflow-hidden border p-3 bg-surface-container-low transition-all duration-200 ${
                              isSelected 
                                ? 'border-primary/50 bg-primary/5 glow-green' 
                                : 'border-outline-variant/60 hover:border-on-surface-variant/40'
                            }`}
                          >
                            <div className="aspect-square relative rounded-lg overflow-hidden mb-2">
                              <img src={pl.artwork} alt={pl.name} className="w-full h-full object-cover" />
                              <div className={`absolute inset-0 bg-primary/20 flex items-center justify-center transition-opacity ${
                                isSelected ? 'opacity-100' : 'opacity-0'
                              }`}>
                                <span className="material-symbols-outlined text-white text-3xl" style={{ fontVariationSettings: "'FILL' 1" }}>check_circle</span>
                              </div>
                            </div>
                            <h4 className="font-sans text-xs font-bold text-white truncate">{pl.name}</h4>
                            <p className="font-mono text-[9px] text-on-surface-variant/70 mt-0.5">{pl.tracksCount} tracks</p>
                          </div>
                        );
                      })}
                    </div>

                    <div className="mt-auto flex justify-between pt-4 border-t border-outline-variant/40">
                      <button onClick={() => setOnboardingStep(2)} className="px-6 py-3 border border-outline-variant text-on-surface font-semibold rounded-xl text-xs">
                        Back
                      </button>
                      <button 
                        disabled={onboardingSelectedIds.length === 0}
                        onClick={() => setOnboardingStep(4)}
                        className={`px-8 py-3 rounded-xl font-bold text-xs flex items-center gap-2 ${
                          onboardingSelectedIds.length > 0 ? 'bg-primary text-on-primary hover:opacity-90' : 'bg-surface-container-high text-on-surface-variant/30 cursor-not-allowed'
                        }`}
                      >
                        <span>Continue ({onboardingSelectedIds.length} Selected)</span>
                        <span className="material-symbols-outlined text-sm">arrow_forward</span>
                      </button>
                    </div>
                  </div>
                )}

                {onboardingStep === 4 && (
                  <div className="flex flex-col items-center text-center animate-in fade-in slide-in-from-bottom-4 duration-300">
                    <div className="relative w-40 h-40 mb-6">
                      <svg className="w-full h-full transform -rotate-90" viewBox="0 0 100 100">
                        <circle className="text-surface-container-high" cx="50" cy="50" fill="none" r="44" stroke="currentColor" strokeWidth="2.5"></circle>
                        <circle className="text-primary" cx="50" cy="50" fill="none" r="44" stroke="currentColor" strokeWidth="2.5" strokeDasharray="276" strokeDashoffset="0"></circle>
                      </svg>
                      <div className="absolute inset-0 flex flex-col items-center justify-center">
                        <span className="material-symbols-outlined text-4xl text-primary animate-bounce">rocket_launch</span>
                        <span className="font-mono text-[9px] text-on-surface-variant uppercase mt-1">VERIFIED</span>
                      </div>
                    </div>

                    <h2 className="font-sans text-2xl md:text-3xl font-bold text-white mb-2">Bridge Verified</h2>
                    <p className="font-sans text-sm text-on-surface-variant max-w-md mb-8">
                      Metadata configurations match correctly. Ready to initialize sync engine.
                    </p>

                    <div className="flex gap-4">
                      <button onClick={() => setOnboardingStep(3)} className="px-6 py-3 border border-outline-variant text-on-surface font-semibold rounded-xl text-xs">
                        Back
                      </button>
                      <button 
                        onClick={() => {
                          const plId = onboardingSelectedIds[0];
                          const playlist = playlistsList.find(p => p.id === plId) || playlistsList[0];
                          startTransfer(playlist);
                        }}
                        className="px-10 py-3 bg-primary text-on-primary font-bold rounded-xl hover:shadow-[0_0_30px_rgba(83,224,118,0.2)] text-xs flex items-center gap-2"
                      >
                        <span>Initialize Bridge Sync</span>
                        <span className="material-symbols-outlined text-sm">double_arrow</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </main>
        )}

        {/* 3. DASHBOARD MAIN CANVAS */}
        {activeRoute === 'dashboard' && (
          <div className="flex flex-row min-h-[calc(100vh-80px)] animate-in fade-in duration-300">
            <aside className="w-64 border-r border-outline-variant bg-surface-container-low flex flex-col p-4 shrink-0 hidden lg:flex">
              <div className="flex items-center gap-3 px-3 py-4 border-b border-outline-variant mb-6">
                <div className="w-9 h-9 rounded-full bg-surface-container-highest overflow-hidden border border-outline-variant flex items-center justify-center">
                  {spotifyProfileImage ? (
                    <img src={spotifyProfileImage} alt="Profile" className="w-full h-full object-cover" />
                  ) : (
                    <div className="w-full h-full bg-primary/20 text-primary flex items-center justify-center font-bold text-xs uppercase">
                      {spotifyUsername ? spotifyUsername.charAt(0) : 'A'}
                    </div>
                  )}
                </div>
                <div>
                  <h4 className="font-sans text-xs font-bold text-white">{spotifyUsername}</h4>
                  <p className="text-[9px] font-mono text-primary uppercase tracking-wider font-semibold">Pro Curator</p>
                </div>
              </div>

              <nav className="flex-grow space-y-1">
                <button 
                  onClick={() => { setActiveTab('home'); setFocusedPlaylist(null); }}
                  className={`w-full flex items-center gap-3 px-4 py-3 rounded-lg font-sans text-xs font-semibold transition-all ${
                    activeTab === 'home' ? 'text-primary bg-primary/10 border-r-4 border-primary' : 'text-on-surface-variant hover:bg-surface-container-highest'
                  }`}
                >
                  <span className="material-symbols-outlined text-lg">home</span>
                  <span>Dashboard Home</span>
                </button>
                <button 
                  onClick={() => { setActiveTab('history'); setFocusedPlaylist(null); }}
                  className={`w-full flex items-center gap-3 px-4 py-3 rounded-lg font-sans text-xs font-semibold transition-all ${
                    activeTab === 'history' ? 'text-primary bg-primary/10 border-r-4 border-primary' : 'text-on-surface-variant hover:bg-surface-container-highest'
                  }`}
                >
                  <span className="material-symbols-outlined text-lg">history</span>
                  <span>Migration Logs</span>
                </button>
                <button 
                  onClick={() => { setActiveTab('services'); setFocusedPlaylist(null); }}
                  className={`w-full flex items-center gap-3 px-4 py-3 rounded-lg font-sans text-xs font-semibold transition-all ${
                    activeTab === 'services' ? 'text-primary bg-primary/10 border-r-4 border-primary' : 'text-on-surface-variant hover:bg-surface-container-highest'
                  }`}
                >
                  <span className="material-symbols-outlined text-lg">settings</span>
                  <span>Connected Hubs</span>
                </button>
              </nav>

              <button 
                onClick={() => { setOnboardingStep(1); setActiveRoute('onboarding'); }}
                className="w-full bg-primary text-on-primary py-3 font-bold rounded-xl hover:opacity-90 text-xs flex items-center justify-center gap-2 mt-auto"
              >
                <span className="material-symbols-outlined text-sm">sync</span>
                <span>Start New Bridge</span>
              </button>
              <button 
                onClick={async () => {
                  await disconnectServices();
                  setActiveRoute('landing');
                }}
                className="w-full border border-outline-variant hover:bg-surface-container-highest text-on-surface py-3 font-bold rounded-xl text-xs flex items-center justify-center gap-2 mt-2"
              >
                <span className="material-symbols-outlined text-sm">logout</span>
                <span>Disconnect Accounts</span>
              </button>
            </aside>

            <main className="flex-grow p-6 md:p-10 max-w-[1400px] mx-auto w-full overflow-y-auto">
              {activeTab === 'home' && (
                <div className="space-y-10">
                  <header>
                    <h2 className="font-sans text-2xl md:text-3xl font-bold text-white font-semibold">
                      {(() => {
                        const hr = new Date().getHours();
                        if (hr < 12) return 'Good Morning';
                        if (hr < 17) return 'Good Afternoon';
                        return 'Good Evening';
                      })()}, {spotifyUsername ? spotifyUsername.split(' ')[0] : 'Alex'}
                    </h2>
                    <p className="font-sans text-xs text-on-surface-variant mt-1">
                      {transferDirection === 'youtube_to_spotify'
                        ? 'Select from your YouTube Music library to bridge tracks to Spotify.'
                        : 'Select from your retrieved Spotify lists to run a migration sync.'}
                    </p>
                  </header>

                  <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                    <div className="glass-card p-5 rounded-2xl">
                      <span className="font-mono text-[10px] text-on-surface-variant uppercase tracking-wider">Playlists Bridged</span>
                      <h3 className="font-sans text-3xl font-bold text-primary mt-2">{totalPlaylistsTransferred}</h3>
                    </div>
                    <div className="glass-card p-5 rounded-2xl">
                      <span className="font-mono text-[10px] text-on-surface-variant uppercase tracking-wider font-semibold">Tracks Synced</span>
                      <h3 className="font-sans text-3xl font-bold text-white mt-2">{totalSongsMigrated}</h3>
                    </div>
                    <div className="glass-card p-5 rounded-2xl">
                      <span className="font-mono text-[10px] text-on-surface-variant uppercase tracking-wider font-semibold">Success Accuracy</span>
                      <h3 className="font-sans text-3xl font-bold text-secondary mt-2">{averageSuccessRate}%</h3>
                    </div>
                    <div className="glass-card p-5 rounded-2xl">
                      <span className="font-mono text-[10px] text-on-surface-variant uppercase tracking-wider">Time Saved</span>
                      <h3 className="font-sans text-3xl font-bold text-white mt-2">{totalHoursSaved}h</h3>
                    </div>
                  </section>



                  <section className="space-y-6">
                    {/* Direction toggle */}
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                      <div>
                        <h3 className="font-sans text-lg font-bold text-white">
                          {transferDirection === 'youtube_to_spotify' ? 'YouTube Music Library' : 'Spotify Library Playlists'}
                        </h3>
                        <p className="font-sans text-xs text-on-surface-variant mt-0.5">Click a playlist card to inspect and migrate.</p>
                      </div>
                      <div className="flex items-center gap-3">
                        {/* Direction Switcher */}
                        <div className="flex items-center bg-surface-container-high border border-outline-variant rounded-full p-1 gap-1">
                          <button
                            id="dir-spotify-to-yt"
                            onClick={() => changeDirection('spotify_to_youtube')}
                            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[10px] font-mono font-bold transition-all ${
                              transferDirection === 'spotify_to_youtube'
                                ? 'bg-primary text-on-primary shadow-sm'
                                : 'text-on-surface-variant hover:text-on-surface'
                            }`}
                          >
                            <svg viewBox="0 0 24 24" className="w-3 h-3" fill="currentColor"><path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.511 17.306c-.221.362-.689.479-1.051.258-2.884-1.762-6.516-2.161-10.793-1.183-.414.095-.828-.163-.923-.578-.095-.414.163-.828.578-.923 4.69-1.071 8.687-.621 11.931 1.375.362.221.479.689.258 1.051zm1.471-3.255c-.278.452-.868.599-1.32.321-3.3-2.029-8.331-2.617-12.233-1.433-.51.155-1.042-.134-1.197-.644-.155-.51.134-1.042.644-1.197 4.453-1.352 10.003-.687 13.784 1.636.452.278.599.868.322 1.32zm.116-3.414C15.19 8.243 8.704 8.028 4.931 9.174c-.604.183-1.24-.162-1.423-.766-.183-.604.162-1.24.766-1.423 4.317-1.31 11.488-1.06 16.079 1.666.544.323.723 1.026.4 1.57-.323.544-1.026.723-1.57.4z"/></svg>
                            SP → YT
                          </button>
                          <button
                            id="dir-yt-to-spotify"
                            onClick={() => changeDirection('youtube_to_spotify')}
                            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[10px] font-mono font-bold transition-all ${
                              transferDirection === 'youtube_to_spotify'
                                ? 'bg-[#ff0000] text-white shadow-sm'
                                : 'text-on-surface-variant hover:text-on-surface'
                            }`}
                          >
                            <svg viewBox="0 0 24 24" className="w-3 h-3" fill="currentColor"><path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/></svg>
                            YT → SP
                          </button>
                        </div>
                        <div className="flex items-center gap-2 w-full sm:w-auto">
                          {/* Manual trigger to invalidate cache and refetch playlists */}
                          <button
                            onClick={async () => {
                              try {
                                triggerNotification("Refreshing playlists from both platforms...");
                                await Promise.all([
                                  axios.get('/api/spotify/playlists', { params: { bypass_cache: true } }),
                                  axios.get('/api/youtube/playlists', { params: { bypass_cache: true } })
                                ]);
                                queryClient.invalidateQueries({ queryKey: ['playlists'] });
                                queryClient.invalidateQueries({ queryKey: ['ytPlaylists'] });
                                triggerNotification("Playlists refreshed successfully!");
                              } catch (err) {
                                console.error(err);
                                triggerNotification("Failed to refresh playlists.", "error");
                              }
                            }}
                            className="flex items-center gap-1.5 px-4 py-2.5 bg-surface-container-low hover:bg-surface-container-high border border-outline-variant text-on-surface font-sans text-xs font-semibold rounded-full transition-colors active:scale-95"
                            title="Refresh Playlists"
                          >
                            <span className="material-symbols-outlined text-[16px] animate-spin-hover">refresh</span>
                            <span>Refresh</span>
                          </button>
                          
                          <div className="relative flex-grow sm:flex-grow-0">
                            <span className="material-symbols-outlined absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant text-[18px]">search</span>
                            <input 
                              value={searchQuery}
                              onChange={(e) => setSearchQuery(e.target.value)}
                              className="bg-surface-container-lowest border border-outline-variant rounded-full py-2.5 pl-10 pr-4 text-xs focus:border-primary focus:ring-1 focus:ring-primary transition-all w-full sm:w-56 outline-none text-on-surface" 
                              placeholder="Search playlists..." 
                              type="text"
                            />
                          </div>
                        </div>
                      </div>
                    </div>

                    {(isPlaylistsLoading && transferDirection === 'spotify_to_youtube') || (isYtPlaylistsLoading && transferDirection === 'youtube_to_spotify') ? (
                      <div className="text-center py-20 text-on-surface-variant">
                        <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4"></div>
                        <p className="font-mono text-xs uppercase">
                          {transferDirection === 'youtube_to_spotify'
                            ? 'Fetching playlist repositories from YouTube Music API...'
                            : 'Fetching playlist repositories from Spotify API...'}
                        </p>
                      </div>
                    ) : (
                      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5 gap-6">
                        {filteredPlaylists.map((pl) => (
                          <div 
                            key={pl.id}
                            onClick={() => setFocusedPlaylist(pl)}
                            className="group cursor-pointer"
                          >
                            <div className="aspect-square relative rounded-xl overflow-hidden glass-card mb-2 transition-transform duration-300 group-hover:scale-[1.02] border-none group-hover:spotify-glow">
                              <img src={pl.artwork || 'https://images.unsplash.com/photo-1514525253344-f814d074358a?auto=format&fit=crop&q=80&w=200&h=200'} alt={pl.name} className="w-full h-full object-cover grayscale-[0.2] group-hover:grayscale-0 transition-all duration-500" />
                              <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity flex items-end p-4">
                                <button className="bg-primary text-on-primary rounded-full p-2.5 shadow-lg transform translate-y-4 group-hover:translate-y-0 transition-transform">
                                  <span className="material-symbols-outlined block text-base" style={{ fontVariationSettings: "'FILL' 1" }}>sync</span>
                                </button>
                              </div>
                            </div>
                            <h4 className="font-sans text-xs font-bold text-white truncate">{pl.name}</h4>
                            <p className="font-mono text-[9px] text-on-surface-variant/70 uppercase mt-0.5">{pl.tracksCount} Tracks • {pl.genre}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </section>

                  {/* Recent Migrations lists */}
                  <section className="glass-card rounded-2xl overflow-hidden border border-outline-variant/60">
                    <div className="px-6 py-5 border-b border-outline-variant/60 flex items-center justify-between bg-surface-container-low/50">
                      <h3 className="font-sans text-sm font-bold text-white">Recent Migrations</h3>
                      <button onClick={() => setActiveTab('history')} className="font-mono text-[10px] text-primary hover:underline uppercase tracking-wider">View All Logs</button>
                    </div>
                    {historyList.length > 0 ? (
                      <div className="overflow-x-auto scrollbar-hide">
                        <table className="w-full text-left">
                          <thead>
                            <tr className="bg-surface-container-high/40 text-[9px] font-mono text-on-surface-variant/60 tracking-wider uppercase border-b border-outline-variant">
                              <th className="px-6 py-4">Playlist</th>
                              <th className="px-6 py-4">Matched / Failed</th>
                              <th className="px-6 py-4">Accuracy</th>
                              <th className="px-6 py-4">Date</th>
                              <th className="px-6 py-4">Link</th>
                              <th className="px-6 py-4 text-right">Action</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-outline-variant/40">
                            {historyList.slice(0, 3).map((hist) => (
                              <tr key={hist.id} className="hover:bg-surface-container-highest/20 transition-colors text-xs">
                                <td className="px-6 py-4">
                                  <div className="flex items-center gap-3">
                                    <img src={hist.playlist_artwork || 'https://images.unsplash.com/photo-1514525253344-f814d074358a?auto=format&fit=crop&q=80&w=200&h=200'} alt={hist.playlist_name} className="w-8 h-8 rounded object-cover" />
                                    <div className="flex flex-col">
                                      <span className="font-semibold text-white">{hist.playlist_name}</span>
                                      <span className="text-[8px] font-mono text-on-surface-variant uppercase tracking-wider flex items-center gap-1 mt-0.5">
                                        {hist.source === 'Spotify' ? (
                                          <span className="text-[#1db954] font-bold">Spotify</span>
                                        ) : (
                                          <span className="text-[#ff0000] font-bold">YouTube Music</span>
                                        )}
                                        <span className="material-symbols-outlined text-[9px]">arrow_right_alt</span>
                                        {hist.destination === 'Spotify' ? (
                                          <span className="text-[#1db954] font-bold">Spotify</span>
                                        ) : (
                                          <span className="text-[#ff0000] font-bold">YouTube Music</span>
                                        )}
                                      </span>
                                    </div>
                                  </div>
                                </td>
                                <td className="px-6 py-4 font-mono text-[10px]">
                                  <span className="text-primary">{hist.matched_tracks_count} Matched</span>
                                  {hist.failed_tracks_count > 0 && <span className="text-error ml-2">• {hist.failed_tracks_count} Fail</span>}
                                </td>
                                <td className="px-6 py-4">
                                  <span className="inline-flex items-center px-2 py-0.5 rounded font-mono text-[10px] font-bold bg-primary/10 text-primary">
                                    {hist.accuracy}%
                                  </span>
                                </td>
                                <td className="px-6 py-4 text-on-surface-variant text-[11px] font-mono">{hist.date}</td>
                                <td className="px-6 py-4">
                                  {hist.youtube_playlist_id && !hist.youtube_playlist_id.startsWith('mock_') ? (
                                    <a 
                                      href={`https://music.youtube.com/playlist?list=${hist.youtube_playlist_id}`} 
                                      target="_blank" 
                                      rel="noreferrer"
                                      className="inline-flex items-center gap-1 text-primary hover:underline font-semibold"
                                    >
                                      <span>Open in YT Music</span>
                                      <span className="material-symbols-outlined text-[14px]">open_in_new</span>
                                    </a>
                                  ) : hist.spotify_playlist_id && !hist.spotify_playlist_id.startsWith('mock_') ? (
                                    <a 
                                      href={`https://open.spotify.com/playlist/${hist.spotify_playlist_id}`} 
                                      target="_blank" 
                                      rel="noreferrer"
                                      className="inline-flex items-center gap-1 text-[#1db954] hover:underline font-semibold"
                                    >
                                      <span>Open in Spotify</span>
                                      <span className="material-symbols-outlined text-[14px]">open_in_new</span>
                                    </a>
                                  ) : (
                                    <span className="text-on-surface-variant/30">—</span>
                                  )}
                                </td>
                                <td className="px-6 py-4 text-right">
                                  <button onClick={() => { setCurrentReport(hist); setActiveRoute('report'); }} className="px-3 py-1.5 bg-surface-container-highest hover:bg-surface-bright border border-outline-variant/60 rounded text-[10px] font-mono uppercase tracking-wider text-on-surface">Report</button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <div className="text-center py-12 text-on-surface-variant/60 font-sans text-xs">No previous migrations found.</div>
                    )}
                  </section>
                </div>
              )}

              {activeTab === 'history' && (
                <div className="space-y-8">
                  <header className="flex justify-between items-center">
                    <div>
                      <h2 className="font-sans text-2xl md:text-3xl font-bold text-white">System Migration History</h2>
                      <p className="font-sans text-xs text-on-surface-variant mt-1">Review or rerun past transfer jobs.</p>
                    </div>
                  </header>

                  {historyList.length > 0 ? (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                      {historyList.map((hist) => (
                        <div key={hist.id} className="glass-card rounded-2xl p-6 border border-outline-variant/60 flex flex-col justify-between">
                          <div>
                            <div className="flex justify-between items-start gap-4">
                              <div className="flex gap-4 items-center">
                                <img src={hist.playlist_artwork || 'https://images.unsplash.com/photo-1514525253344-f814d074358a?auto=format&fit=crop&q=80&w=200&h=200'} alt={hist.playlist_name} className="w-16 h-16 rounded-xl object-cover" />
                                <div>
                                  <h4 className="font-sans text-sm font-bold text-white">{hist.playlist_name}</h4>
                                  <p className="text-[10px] font-mono text-on-surface-variant mt-0.5">{hist.total_tracks} Tracks • Synced {hist.date}</p>
                                  <p className="text-[9px] font-mono text-on-surface-variant uppercase tracking-wider flex items-center gap-1 mt-1">
                                    {hist.source === 'Spotify' ? (
                                      <span className="text-[#1db954] font-bold">Spotify</span>
                                    ) : (
                                      <span className="text-[#ff0000] font-bold">YouTube Music</span>
                                    )}
                                    <span className="material-symbols-outlined text-[10px]">arrow_right_alt</span>
                                    {hist.destination === 'Spotify' ? (
                                      <span className="text-[#1db954] font-bold">Spotify</span>
                                    ) : (
                                      <span className="text-[#ff0000] font-bold">YouTube Music</span>
                                    )}
                                  </p>
                                  {hist.youtube_playlist_id && !hist.youtube_playlist_id.startsWith('mock_') ? (
                                    <a 
                                      href={`https://music.youtube.com/playlist?list=${hist.youtube_playlist_id}`} 
                                      target="_blank" 
                                      rel="noreferrer"
                                      className="inline-flex items-center gap-1 text-[10px] font-mono text-primary hover:underline mt-1 font-semibold"
                                    >
                                      <span>Open in YT Music</span>
                                      <span className="material-symbols-outlined text-[10px]">open_in_new</span>
                                    </a>
                                  ) : hist.spotify_playlist_id && !hist.spotify_playlist_id.startsWith('mock_') ? (
                                    <a 
                                      href={`https://open.spotify.com/playlist/${hist.spotify_playlist_id}`} 
                                      target="_blank" 
                                      rel="noreferrer"
                                      className="inline-flex items-center gap-1 text-[10px] font-mono text-[#1db954] hover:underline mt-1 font-semibold"
                                    >
                                      <span>Open in Spotify</span>
                                      <span className="material-symbols-outlined text-[10px]">open_in_new</span>
                                    </a>
                                  ) : null}

                                </div>
                              </div>
                              <span className="bg-primary/10 text-primary px-2 py-0.5 rounded font-mono text-[9px] uppercase tracking-wider font-bold">Completed</span>
                            </div>

                            <div className="grid grid-cols-3 gap-3 my-5 py-3 border-y border-outline-variant/40 font-mono text-[10px]">
                              <div>
                                <span className="text-on-surface-variant/60 block">ACCURACY</span>
                                <span className="text-white font-bold">{hist.accuracy}%</span>
                              </div>
                              <div>
                                <span className="text-on-surface-variant/60 block">MATCHED</span>
                                <span className="text-primary font-bold">{hist.matched_tracks_count} / {hist.total_tracks}</span>
                              </div>
                              <div>
                                <span className="text-on-surface-variant/60 block">DURATION</span>
                                <span className="text-white font-bold">{hist.duration}</span>
                              </div>
                            </div>
                          </div>

                          <div className="flex gap-2">
                            <button onClick={() => { setCurrentReport(hist); setActiveRoute('report'); }} className="flex-grow bg-surface-container-high border border-outline-variant hover:bg-surface-container-highest py-2.5 rounded-lg text-xs font-bold text-on-surface flex items-center justify-center gap-1.5">
                              <span className="material-symbols-outlined text-sm">visibility</span>
                              <span>View Report</span>
                            </button>
                            <button onClick={() => duplicateTransfer(hist)} className="flex-grow bg-primary text-on-primary py-2.5 rounded-lg text-xs font-bold hover:opacity-90 active:scale-95 transition-all flex items-center justify-center gap-1.5">
                              <span className="material-symbols-outlined text-sm">sync</span>
                              <span>Re-Bridge</span>
                            </button>
                            {hist.failed_tracks_count > 0 && (
                              <button onClick={() => retryFailedOnly(hist)} className="bg-secondary/20 border border-secondary/30 text-[#ffb4a8] hover:bg-secondary/35 p-2.5 rounded-lg">
                                <span className="material-symbols-outlined text-base">refresh</span>
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <section className="flex flex-col items-center justify-center text-center max-w-2xl mx-auto py-16">
                      <div className="relative w-full aspect-video mb-8 glass-panel rounded-2xl overflow-hidden flex items-center justify-center border-outline-variant/60 shadow-xl">
                        <svg className="w-full h-auto max-w-xs opacity-40" fill="none" height="150" viewBox="0 0 400 200" width="300" xmlns="http://www.w3.org/2000/svg">
                          <circle className="stalled-node" cx="50" cy="100" fill="#53e076" r="4"></circle>
                          <circle cx="350" cy="100" fill="#3d4a3d" r="4"></circle>
                          <path d="M54 100H346" stroke="#27272A" strokeDasharray="8 8" strokeWidth="1"></path>
                        </svg>
                      </div>
                      <span className="font-mono text-[9px] text-primary uppercase tracking-widest font-semibold bg-primary/10 px-2 py-0.5 rounded">System Log: Empty</span>
                      <h3 className="font-sans text-xl font-bold text-white mt-4">No Historical Transfers</h3>
                      <p className="font-sans text-sm text-on-surface-variant max-w-md mt-2">Database entries are currently empty. Run your first sync to build records.</p>
                    </section>
                  )}
                </div>
              )}

              {activeTab === 'services' && (
                <div className="space-y-8">
                  <header>
                    <h2 className="font-sans text-2xl md:text-3xl font-bold text-white">Services Configuration</h2>
                    <p className="font-sans text-xs text-on-surface-variant mt-1">Manage linked credentials for music transfers.</p>
                  </header>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6 max-w-4xl">
                    <div className={`glass-card p-6 rounded-2xl border flex flex-col justify-between ${
                      connectedServices.spotify ? 'border-primary/30 bg-primary/5' : 'border-outline-variant/60'
                    }`}>
                      <div className="flex items-center gap-4">
                        <div className="w-12 h-12 rounded-xl bg-surface-container-highest border border-outline-variant flex items-center justify-center">
                          <svg viewBox="0 0 24 24" className={`w-6 h-6 ${connectedServices.spotify ? 'text-primary' : 'text-on-surface-variant/40'}`} fill="currentColor">
                            <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.511 17.306c-.221.362-.689.479-1.051.258-2.884-1.762-6.516-2.161-10.793-1.183-.414.095-.828-.163-.923-.578-.095-.414.163-.828.578-.923 4.69-1.071 8.687-.621 11.931 1.375.362.221.479.689.258 1.051zm1.471-3.255c-.278.452-.868.599-1.32.321-3.3-2.029-8.331-2.617-12.233-1.433-.51.155-1.042-.134-1.197-.644-.155-.51.134-1.042.644-1.197 4.453-1.352 10.003-.687 13.784 1.636.452.278.599.868.322 1.32zm.116-3.414C15.19 8.243 8.704 8.028 4.931 9.174c-.604.183-1.24-.162-1.423-.766-.183-.604.162-1.24.766-1.423 4.317-1.31 11.488-1.06 16.079 1.666.544.323.723 1.026.4 1.57-.323.544-1.026.723-1.57.4z"/>
                          </svg>
                        </div>
                        <div>
                          <h4 className="font-sans text-sm font-bold text-white">Spotify</h4>
                          <span className={`text-[10px] font-mono uppercase tracking-wider ${connectedServices.spotify ? 'text-primary font-bold' : 'text-on-surface-variant/40'}`}>
                            {connectedServices.spotify ? 'Linked (OAuth)' : 'Not Connected'}
                          </span>
                        </div>
                      </div>
                      <div className="mt-8 flex justify-end">
                        {connectedServices.spotify ? (
                          <button onClick={disconnectServices} className="px-4 py-2 border border-outline-variant hover:bg-surface-container-highest text-on-surface font-semibold rounded-lg text-xs">Disconnect</button>
                        ) : (
                          <button onClick={() => connectPlatform('spotify')} className="px-4 py-2 bg-primary text-on-primary font-bold rounded-lg text-xs">Connect Spotify</button>
                        )}
                      </div>
                    </div>

                    <div className={`glass-card p-6 rounded-2xl border flex flex-col justify-between ${
                      connectedServices.youtubeMusic ? 'border-secondary/30 bg-secondary/5' : 'border-outline-variant/60'
                    }`}>
                      <div className="flex items-center gap-4">
                        <div className="w-12 h-12 rounded-xl bg-surface-container-highest border border-outline-variant flex items-center justify-center">
                          <svg viewBox="0 0 24 24" className={`w-6 h-6 ${connectedServices.youtubeMusic ? 'text-secondary' : 'text-on-surface-variant/40'}`} fill="currentColor">
                            <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
                          </svg>
                        </div>
                        <div>
                          <h4 className="font-sans text-sm font-bold text-white">YouTube Music</h4>
                          <span className={`text-[10px] font-mono uppercase tracking-wider ${connectedServices.youtubeMusic ? 'text-[#ffb4a8] font-bold' : 'text-on-surface-variant/40'}`}>
                            {connectedServices.youtubeMusic ? 'Linked' : 'Not Connected'}
                          </span>
                        </div>
                      </div>
                      <div className="mt-8 flex justify-end">
                        {connectedServices.youtubeMusic ? (
                          <button onClick={() => setConnectedServices(c => ({ ...c, youtubeMusic: false }))} className="px-4 py-2 border border-outline-variant hover:bg-surface-container-highest text-on-surface font-semibold rounded-lg text-xs">Disconnect</button>
                        ) : (
                          <button onClick={() => connectPlatform('youtubeMusic')} className="px-4 py-2 bg-secondary text-on-secondary font-bold rounded-lg text-xs">Connect YouTube Music</button>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </main>

            {focusedPlaylist && (
              <div className="fixed inset-0 z-40 bg-black/60 backdrop-blur-xs flex justify-end" onClick={() => setFocusedPlaylist(null)}>
                <div className="w-full max-w-md bg-surface-container-high border-l border-outline-variant h-full p-6 flex flex-col justify-between overflow-y-auto animate-in slide-in-from-right-full duration-300" onClick={(e) => e.stopPropagation()}>
                  <div>
                    <div className="flex justify-between items-center pb-4 border-b border-outline-variant/40 mb-6">
                      <h3 className="font-sans text-lg font-bold text-white">Playlist Details</h3>
                      <button onClick={() => setFocusedPlaylist(null)} className="material-symbols-outlined text-on-surface-variant hover:text-on-surface p-1">close</button>
                    </div>

                    <div className="flex gap-4 items-center mb-6">
                      <img src={focusedPlaylist.artwork || 'https://images.unsplash.com/photo-1514525253344-f814d074358a?auto=format&fit=crop&q=80&w=200&h=200'} alt={focusedPlaylist.name} className="w-24 h-24 rounded-xl object-cover border border-outline-variant/40" />
                      <div>
                        <h4 className="font-sans text-base font-bold text-white">{focusedPlaylist.name}</h4>
                        <p className="text-xs text-on-surface-variant font-medium mt-0.5">{focusedPlaylist.genre}</p>
                        <p className="text-[10px] font-mono text-on-surface-variant/60 mt-1 uppercase">
                          {focusedPlaylist.tracksCount} Tracks • {(() => {
                            const tracks = (focusedPlaylistTracks || focusedPlaylist?.tracks) || [];
                            if (tracks.length > 0) {
                              let totalSeconds = 0;
                              tracks.forEach(t => {
                                if (!t.duration) return;
                                const parts = t.duration.split(':');
                                if (parts.length === 2) {
                                  totalSeconds += parseInt(parts[0], 10) * 60 + parseInt(parts[1], 10);
                                } else if (parts.length === 3) {
                                  totalSeconds += parseInt(parts[0], 10) * 3600 + parseInt(parts[1], 10) * 60 + parseInt(parts[2], 10);
                                }
                              });
                              if (totalSeconds > 0) {
                                if (totalSeconds < 3600) {
                                  const m = Math.floor(totalSeconds / 60);
                                  const s = totalSeconds % 60;
                                  return `${m}m ${s.toString().padStart(2, '0')}s`;
                                } else {
                                  const h = Math.floor(totalSeconds / 3600);
                                  const m = Math.floor((totalSeconds % 3600) / 60);
                                  return `${h}h ${m}m`;
                                }
                              }
                            }
                            return focusedPlaylist?.duration || "0m";
                          })()}
                        </p>
                      </div>
                    </div>

                    <div className="bg-primary/5 border border-primary/20 rounded-xl p-4 mb-6">
                      <div className="flex items-center justify-between mb-2">
                        <span className="font-mono text-[9px] text-primary uppercase tracking-widest font-bold">Bridge Match Analysis</span>
                        <span className="font-mono text-xs text-primary font-bold">{focusedPlaylist.successRate}% Success</span>
                      </div>
                      <p className="font-sans text-[11px] text-on-surface-variant leading-relaxed">
                        Estimated success rate calculated based on index match confidence levels.
                      </p>
                    </div>

                    <div className="mb-6">
                      <h5 className="font-sans text-xs font-bold text-white mb-3 uppercase tracking-wider text-on-surface-variant">Tracks Preview</h5>
                      
                      {isTracksLoading && !isYtSandboxPlaylist ? (
                        <div className="flex flex-col items-center justify-center py-8 gap-2">
                          <div className="w-6 h-6 rounded-full border-2 border-primary/20 border-t-primary animate-spin"></div>
                          <span className="text-[10px] font-mono text-on-surface-variant/70 uppercase">Loading tracklist...</span>
                        </div>
                      ) : (focusedPlaylistTracks || focusedPlaylist?.tracks || []).length === 0 ? (
                        <div className="text-center py-6 text-on-surface-variant text-[11px]">No tracks found in this playlist.</div>
                      ) : (
                        <div className="space-y-2 max-h-[220px] overflow-y-auto pr-1 custom-scrollbar">
                          {(focusedPlaylistTracks || focusedPlaylist?.tracks || []).map((track, i) => (
                            <div key={track.id || i} className="flex items-center justify-between p-2.5 rounded-xl bg-surface-container-highest/20 border border-outline-variant/10 hover:bg-surface-container-highest/40 transition-colors">
                              <div className="flex items-center gap-3 overflow-hidden">
                                <span className="font-mono text-[10px] text-on-surface-variant/50 w-4 text-right shrink-0">{i + 1}</span>
                                <div className="overflow-hidden">
                                  <div className="text-xs font-semibold text-white truncate">{track.title}</div>
                                  <div className="text-[10px] text-on-surface-variant truncate mt-0.5">{track.artist}</div>
                                </div>
                              </div>
                              <span className="font-mono text-[10px] text-on-surface-variant/60 shrink-0 ml-2">{track.duration}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                  </div>

                  <div className="pt-6 border-t border-outline-variant/40 mt-6 flex gap-3">
                    <button onClick={() => setFocusedPlaylist(null)} className="flex-1 py-3 border border-outline text-on-surface font-semibold rounded-xl text-xs hover:bg-surface-container-highest transition-colors">Close</button>
                    <button onClick={() => startTransfer(focusedPlaylist)} className="flex-grow flex items-center justify-center gap-1.5 bg-primary text-on-primary py-3 rounded-xl text-xs font-bold hover:opacity-90 transition-all">
                      <span className="material-symbols-outlined text-sm">sync</span>
                      <span>Initialize Bridge</span>
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* 4. ACTIVE TRANSFER SESSION VIEW */}
        {activeRoute === 'transfer' && activeTransfer && (
          <main className="pt-8 pb-16 px-6 max-w-container-max mx-auto min-h-[calc(100vh-80px)] flex flex-col items-center justify-center animate-in fade-in duration-500">
            <div className="w-full max-w-4xl glass-card rounded-2xl p-8 md:p-10 mb-8 relative overflow-hidden border-outline-variant/60 shadow-2xl">
              <div className="absolute top-0 right-0 w-64 h-64 bg-primary/10 blur-[100px] rounded-full pointer-events-none"></div>
              
              <MusicFlowVisualizer isTransferring={activeTransfer.status === 'running'} progress={Math.round((activeTransfer.currentTrackIndex / activeTransfer.totalTracks) * 100)} direction={transferDirection} />

              <div className="mt-8 flex flex-col md:flex-row items-center justify-between gap-4 border-t border-outline-variant/40 pt-6">
                <div>
                  <h4 className="font-sans text-xs text-on-surface-variant font-medium">PLAYLIST TRANSFER PIPELINE</h4>
                  <h3 className="font-sans text-lg font-bold text-white mt-1">{activeTransfer.playlistName}</h3>
                </div>
                <div className="text-center md:text-right">
                  <div className="font-mono text-3xl font-bold text-primary">
                    {Math.round((activeTransfer.currentTrackIndex / activeTransfer.totalTracks) * 100)}%
                  </div>
                  <p className="font-mono text-[10px] text-on-surface-variant uppercase mt-1">
                    Matching Track {activeTransfer.currentTrackIndex} of {activeTransfer.totalTracks}
                  </p>
                </div>
              </div>

              <div className="mt-6 w-full">
                <div className="h-1.5 w-full bg-surface-container-highest rounded-full overflow-hidden">
                  <div className="h-full bg-gradient-to-r from-primary to-secondary transition-all duration-300" style={{ width: `${Math.round((activeTransfer.currentTrackIndex / activeTransfer.totalTracks) * 100)}%` }}></div>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 w-full max-w-4xl">
              <div className="md:col-span-2 glass-card rounded-2xl p-6 flex flex-col justify-between border-outline-variant/60">
                <div>
                  <div className="flex items-center gap-2 mb-4">
                    <span className={`w-2 h-2 rounded-full ${activeTransfer.status === 'running' ? 'bg-primary animate-pulse' : 'bg-yellow-500'}`}></span>
                    <span className="font-mono text-[9px] text-primary uppercase font-bold tracking-widest">
                      {activeTransfer.status === 'running' ? 'Currently Matching' : 'Transfer Paused'}
                    </span>
                  </div>

                  {activeTransfer.currentTrack ? (
                    <div className="flex items-center gap-4 animate-in fade-in duration-300">
                      <div className="w-14 h-14 rounded-lg bg-surface-container-high overflow-hidden flex items-center justify-center border border-outline-variant">
                        {transferDirection === 'youtube_to_spotify' ? (
                          <svg viewBox="0 0 24 24" className="w-8 h-8 text-[#ff0000]" fill="currentColor">
                            <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
                          </svg>
                        ) : (
                          <svg viewBox="0 0 24 24" className="w-8 h-8 text-[#1db954]" fill="currentColor">
                            <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.511 17.306c-.221.362-.689.479-1.051.258-2.884-1.762-6.516-2.161-10.793-1.183-.414.095-.828-.163-.923-.578-.095-.414.163-.828.578-.923 4.69-1.071 8.687-.621 11.931 1.375.362.221.479.689.258 1.051zm1.471-3.255c-.278.452-.868.599-1.32.321-3.3-2.029-8.331-2.617-12.233-1.433-.51.155-1.042-.134-1.197-.644-.155-.51.134-1.042.644-1.197 4.453-1.352 10.003-.687 13.784 1.636.452.278.599.868.322 1.32zm.116-3.414C15.19 8.243 8.704 8.028 4.931 9.174c-.604.183-1.24-.162-1.423-.766-.183-.604.162-1.24.766-1.423 4.317-1.31 11.488-1.06 16.079 1.666.544.323.723 1.026.4 1.57-.323.544-1.026.723-1.57.4z"/>
                          </svg>
                        )}
                      </div>
                      <div className="min-w-0 flex-grow">
                        <h3 className="font-sans text-sm font-bold text-white truncate">{activeTransfer.currentTrack.title}</h3>
                        <p className="text-xs text-on-surface-variant truncate">{activeTransfer.currentTrack.artist}</p>
                      </div>
                    </div>
                  ) : (
                    <div className="text-on-surface-variant/40 font-sans text-xs italic py-4">Initializing matching algorithm...</div>
                  )}
                </div>

                <div className="mt-6 flex gap-6 text-xs font-mono border-t border-outline-variant/30 pt-4">
                  <div>
                    <span className="text-[9px] text-on-surface-variant/60 uppercase block">Engine confidence</span>
                    <span className="text-primary font-bold">
                      {activeTransfer.currentTrack && activeTransfer.currentTrack.status !== 'failed' 
                        ? `${activeTransfer.currentTrack.confidence}%` 
                        : 'Checking...'}
                    </span>
                  </div>
                </div>
              </div>

              <div className="glass-card rounded-2xl p-6 flex flex-col justify-center items-center text-center border-outline-variant/60">
                <span className="font-mono text-[10px] text-on-surface-variant uppercase tracking-wider">Tracks Resolved</span>
                <div className="font-sans text-4xl font-bold text-white mt-3">
                  {activeTransfer.matchedCount + activeTransfer.failedCount}
                </div>
                <p className="text-[10px] text-on-surface-variant font-mono mt-1">of {activeTransfer.totalTracks} total tracks</p>
              </div>

              <div className="md:col-span-3 glass-card rounded-2xl p-6 border-outline-variant/60">
                <div className="flex justify-between items-center mb-4 border-b border-outline-variant/40 pb-3">
                  <h3 className="font-sans text-xs font-bold text-white uppercase tracking-wider">Live Bridge Pipeline Activity</h3>
                  <span className="font-mono text-[9px] text-on-surface-variant">Console Logs</span>
                </div>
                <div className="space-y-2.5 max-h-[160px] overflow-y-auto pr-2 custom-scrollbar font-mono text-[10px] text-on-surface-variant leading-relaxed">
                  {activeTransfer.logs.map((log, i) => (
                    <div key={i} className="py-1 border-b border-outline-variant/20 last:border-none">
                      {log}
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="mt-8 flex gap-4 w-full max-w-4xl justify-center font-semibold">
              <button onClick={togglePauseTransfer} className="px-8 py-3 rounded-xl border border-outline hover:bg-surface-container-highest text-on-surface text-xs flex items-center gap-1.5">
                <span className="material-symbols-outlined text-base">
                  {activeTransfer.status === 'running' ? 'pause_circle' : 'play_circle'}
                </span>
                <span>{activeTransfer.status === 'running' ? 'Pause Sync' : 'Resume Sync'}</span>
              </button>
              <button onClick={cancelTransfer} className="px-8 py-3 rounded-xl bg-error-container/20 border border-error/30 text-error hover:bg-error-container/30 text-xs flex items-center gap-1.5">
                <span className="material-symbols-outlined text-base">cancel</span>
                <span>Cancel</span>
              </button>
            </div>
          </main>
        )}

        {/* 5. MIGRATION COMPLETED REPORT VIEW */}
        {activeRoute === 'report' && currentReport && (
          <main className="pt-8 pb-16 px-6 max-w-container-max mx-auto animate-in fade-in duration-500">
            <header className="text-center mb-10">
              <div className="relative w-full max-w-2xl mx-auto h-24 overflow-hidden rounded-xl bg-surface-container-lowest/30 border border-outline-variant/20 flex items-center justify-between px-16 mb-8">
                {/* Source Platform */}
                <div className={`z-10 flex flex-col items-center gap-1 ${currentReport.destination === 'Spotify' ? 'opacity-60' : ''}`}>
                  {currentReport.source === 'Spotify' ? (
                    <div className="w-11 h-11 rounded-full bg-[#1db954]/20 border border-[#1db954]/50 flex items-center justify-center shadow-[0_0_20px_rgba(29,185,84,0.15)] ring-4 ring-primary/10">
                      <svg viewBox="0 0 24 24" className="w-5 h-5 text-[#1db954]" fill="currentColor">
                        <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.511 17.306c-.221.362-.689.479-1.051.258-2.884-1.762-6.516-2.161-10.793-1.183-.414.095-.828-.163-.923-.578-.095-.414.163-.828.578-.923 4.69-1.071 8.687-.621 11.931 1.375.362.221.479.689.258 1.051zm1.471-3.255c-.278.452-.868.599-1.32.321-3.3-2.029-8.331-2.617-12.233-1.433-.51.155-1.042-.134-1.197-.644-.155-.51.134-1.042.644-1.197 4.453-1.352 10.003-.687 13.784 1.636.452.278.599.868.322 1.32zm.116-3.414C15.19 8.243 8.704 8.028 4.931 9.174c-.604.183-1.24-.162-1.423-.766-.183-.604.162-1.24.766-1.423 4.317-1.31 11.488-1.06 16.079 1.666.544.323.723 1.026.4 1.57-.323.544-1.026.723-1.57.4z"/>
                      </svg>
                    </div>
                  ) : (
                    <div className="w-11 h-11 rounded-full bg-[#ff0000]/20 border border-[#ff0000]/50 flex items-center justify-center shadow-[0_0_20px_rgba(255,0,0,0.15)] ring-4 ring-primary/10">
                      <svg viewBox="0 0 24 24" className="w-5 h-5 text-[#ff0000]" fill="currentColor">
                        <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
                      </svg>
                    </div>
                  )}
                  <span className="text-[8px] font-mono text-on-surface-variant uppercase tracking-wider">{currentReport.source}</span>
                </div>

                {/* Shimmer Line */}
                <div className="absolute inset-x-0 top-1/2 -translate-y-1/2 h-[1px] bg-outline-variant/30 mx-24">
                  <div className={`h-full bg-gradient-to-r ${currentReport.destination === 'Spotify' ? 'from-[#ff0000]/50 via-primary to-[#1db954]/50' : 'from-[#1db954]/50 via-primary to-[#ff0000]/50'} w-full`}></div>
                </div>

                {/* Destination Platform */}
                <div className={`z-10 flex flex-col items-center gap-1 ${currentReport.destination !== 'Spotify' ? 'opacity-60' : ''}`}>
                  {currentReport.destination === 'Spotify' ? (
                    <div className="w-11 h-11 rounded-full bg-[#1db954]/20 border border-[#1db954]/50 flex items-center justify-center shadow-[0_0_20px_rgba(29,185,84,0.15)] ring-4 ring-primary/10">
                      <svg viewBox="0 0 24 24" className="w-5 h-5 text-[#1db954]" fill="currentColor">
                        <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.511 17.306c-.221.362-.689.479-1.051.258-2.884-1.762-6.516-2.161-10.793-1.183-.414.095-.828-.163-.923-.578-.095-.414.163-.828.578-.923 4.69-1.071 8.687-.621 11.931 1.375.362.221.479.689.258 1.051zm1.471-3.255c-.278.452-.868.599-1.32.321-3.3-2.029-8.331-2.617-12.233-1.433-.51.155-1.042-.134-1.197-.644-.155-.51.134-1.042.644-1.197 4.453-1.352 10.003-.687 13.784 1.636.452.278.599.868.322 1.32zm.116-3.414C15.19 8.243 8.704 8.028 4.931 9.174c-.604.183-1.24-.162-1.423-.766-.183-.604.162-1.24.766-1.423 4.317-1.31 11.488-1.06 16.079 1.666.544.323.723 1.026.4 1.57-.323.544-1.026.723-1.57.4z"/>
                      </svg>
                    </div>
                  ) : (
                    <div className="w-11 h-11 rounded-full bg-[#ff0000]/20 border border-[#ff0000]/50 flex items-center justify-center shadow-[0_0_20px_rgba(255,0,0,0.15)] ring-4 ring-primary/10">
                      <svg viewBox="0 0 24 24" className="w-5 h-5 text-[#ff0000]" fill="currentColor">
                        <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
                      </svg>
                    </div>
                  )}
                  <span className="text-[8px] font-mono text-primary uppercase tracking-widest font-bold">{currentReport.destination}</span>
                </div>
              </div>

              <div className="inline-flex items-center justify-center p-4 rounded-full bg-primary/10 mb-4 success-glow">
                <span className="material-symbols-outlined text-primary text-4xl" style={{ fontVariationSettings: "'FILL' 1" }}>check_circle</span>
              </div>
              <h2 className="font-sans text-2xl md:text-3xl font-bold text-white font-semibold">Bridge Migration Finished</h2>
              <p className="font-sans text-xs text-on-surface-variant max-w-xl mx-auto mt-2 leading-relaxed">
                Your playlist has been successfully compiled and synchronized in the destination database.
              </p>
            </header>

            <section className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-10">
              <div className="glass-card p-6 rounded-2xl border-outline-variant/60">
                <span className="font-mono text-[10px] text-on-surface-variant uppercase tracking-wider block mb-1">Total Tracks Compiled</span>
                <div className="flex items-baseline gap-2">
                  <span className="font-sans text-2xl font-bold text-white">{currentReport.total_tracks}</span>
                </div>
              </div>
              
              <div className="glass-card p-6 rounded-2xl border-outline-variant/60">
                <span className="font-mono text-[10px] text-on-surface-variant uppercase tracking-wider block mb-1">Fidelity Match Accuracy</span>
                <div className="flex items-baseline gap-2">
                  <span className="font-sans text-2xl font-bold text-white">{currentReport.accuracy}%</span>
                  <span className="font-mono text-[10px] text-primary">{currentReport.matched_tracks_count} / {currentReport.total_tracks} Songs</span>
                </div>
              </div>

              <div className="glass-card p-6 rounded-2xl border-outline-variant/60">
                <span className="font-mono text-[10px] text-on-surface-variant uppercase tracking-wider block mb-1">Bridge Compilation Time</span>
                <div className="flex items-baseline gap-2">
                  <span className="font-sans text-2xl font-bold text-white">{currentReport.duration}</span>
                </div>
              </div>
            </section>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
              <section className="lg:col-span-8 space-y-4">
                <div className="flex justify-between items-center border-b border-outline-variant/40 pb-3">
                  <h3 className="font-sans text-sm font-bold text-white uppercase tracking-wider">Successfully Synced</h3>
                  <span className="font-mono text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded font-bold">
                    {currentReport.matched_tracks_count} Tracks
                  </span>
                </div>

                <div className="glass-card rounded-2xl overflow-hidden border border-outline-variant/60">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left">
                      <thead>
                        <tr className="bg-surface-container-high/40 text-[9px] font-mono text-on-surface-variant/60 uppercase border-b border-outline-variant">
                          <th className="p-4 w-12">#</th>
                          <th className="p-4">Title</th>
                          <th className="p-4">Artist</th>
                          <th className="p-4 text-right">Confidence</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-outline-variant/30 text-xs">
                        {currentReport.tracks.filter(t => t.status === 'matched').map((track, index) => (
                          <tr key={track.id || index} className="hover:bg-surface-container-highest/20 transition-colors">
                            <td className="p-4 font-mono text-on-surface-variant/50">{(index + 1).toString().padStart(2, '0')}</td>
                            <td className="p-4 font-semibold text-white truncate max-w-[180px]">{track.title}</td>
                            <td className="p-4 text-on-surface-variant truncate max-w-[140px]">{track.artist}</td>
                            <td className="p-4 text-right font-mono text-[10px] text-primary">{track.confidence}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </section>

              <section className="lg:col-span-4 space-y-4">
                <div className="flex justify-between items-center border-b border-outline-variant/40 pb-3">
                  <h3 className="font-sans text-sm font-bold text-white uppercase tracking-wider">Requires Attention</h3>
                  <span className={`font-mono text-[10px] px-2 py-0.5 rounded font-bold ${
                    currentReport.failed_tracks_count > 0 ? 'bg-error-container/20 text-error' : 'bg-primary/10 text-primary'
                  }`}>
                    {currentReport.failed_tracks_count} Unresolved
                  </span>
                </div>

                <div className="space-y-4">
                  {currentReport.tracks.filter(t => t.status === 'failed').length > 0 ? (
                    currentReport.tracks.filter(t => t.status === 'failed').map((track) => (
                      <div key={track.id || track.title} className="glass-card p-5 rounded-2xl border border-error-container/30 border-l-4 border-l-error flex flex-col justify-between h-44">
                        <div className="flex justify-between items-start gap-2">
                          <div className="min-w-0">
                            <h4 className="font-sans text-xs font-bold text-white truncate">{track.title}</h4>
                            <p className="text-[10px] text-on-surface-variant truncate mt-0.5">{track.artist || 'Unknown Artist'}</p>
                          </div>
                          <span className="material-symbols-outlined text-error text-lg shrink-0">warning</span>
                        </div>
                        
                        <span className="font-mono text-[9px] text-on-surface-variant/60 block mt-2 uppercase tracking-wider font-semibold">
                          REASON: {track.reason}
                        </span>

                        <div className="flex gap-2 mt-4">
                          <button 
                            onClick={() => triggerNotification(`Retrying match signature mapping for: "${track.title}"`)}
                            className="flex-1 bg-surface-container-high border border-outline-variant/60 hover:bg-surface-container-highest py-2 rounded font-mono text-[10px] font-bold text-on-surface uppercase tracking-wider"
                          >
                            Retry
                          </button>
                          <button 
                            onClick={() => setSelectedFailedTrack({
                              ...track,
                              // Ensure alternatives exists
                              alternatives: track.alternatives || [
                                { "id": "alt_y1", "title": `${track.title} (Remix)`, "artist": track.artist, "album": "Custom Vaults", "duration": track.duration || "3:00", "confidence": 91 },
                                { "id": "alt_y2", "title": `${track.title} (Live)`, "artist": track.artist, "album": "Live Sessions", "duration": track.duration || "3:00", "confidence": 85 }
                              ]
                            })}
                            className="flex-grow bg-primary text-on-primary font-bold hover:opacity-90 py-2 rounded font-mono text-[10px] uppercase tracking-wider text-center"
                          >
                            Resolve
                          </button>
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="glass-card p-6 rounded-2xl border-outline-variant/60 text-center py-12 text-on-surface-variant/70 border border-dashed font-sans text-xs">
                      <span className="material-symbols-outlined text-primary text-4xl block mb-2">thumb_up</span>
                      <span>Perfect Sync! No tracks require review.</span>
                    </div>
                  )}
                </div>
              </section>
            </div>

            <footer className="mt-12 flex flex-col sm:flex-row gap-4 justify-center items-center font-semibold">
              {currentReport && currentReport.destination === 'Spotify' ? (
                <button 
                  onClick={() => {
                    if (currentReport && currentReport.spotify_playlist_id) {
                      triggerNotification("Opening Spotify playlist...");
                      window.open(`https://open.spotify.com/playlist/${currentReport.spotify_playlist_id}`, "_blank");
                    } else {
                      triggerNotification("No Spotify playlist associated with this report.", "error");
                    }
                  }}
                  className="w-full sm:w-auto px-10 py-3.5 bg-[#1db954] text-white font-bold rounded-full hover:scale-105 transition-transform text-xs flex items-center justify-center gap-1.5"
                >
                  <span>Open Spotify Playlist</span>
                  <span className="material-symbols-outlined text-sm">open_in_new</span>
                </button>
              ) : (
                <button 
                  onClick={() => {
                    if (currentReport && currentReport.youtube_playlist_id) {
                      triggerNotification("Opening YouTube Music playlist...");
                      window.open(`https://music.youtube.com/playlist?list=${currentReport.youtube_playlist_id}`, "_blank");
                    } else {
                      triggerNotification("No YouTube Music playlist associated with this report.", "error");
                    }
                  }}
                  className="w-full sm:w-auto px-10 py-3.5 bg-primary text-on-primary font-bold rounded-full hover:scale-105 transition-transform text-xs flex items-center justify-center gap-1.5"
                >
                  <span>Open YouTube Music</span>
                  <span className="material-symbols-outlined text-sm">open_in_new</span>
                </button>
              )}
              <button 
                onClick={() => navigateTo('dashboard')}
                className="w-full sm:w-auto px-10 py-3.5 border border-outline text-on-surface font-semibold rounded-full hover:bg-surface-container-highest transition-colors text-xs flex items-center justify-center gap-1.5"
              >
                <span className="material-symbols-outlined text-sm">sync_alt</span>
                <span>Transfer Another</span>
              </button>
            </footer>
          </main>
        )}

      </div>

      {/* Footer bar */}
      <footer className="w-full py-10 border-t border-outline-variant/40 bg-background/50 text-[11px] text-on-surface-variant/50 font-mono uppercase tracking-wider">
        <div className="flex flex-col md:flex-row justify-between items-center px-6 max-w-container-max mx-auto gap-4">
          <div>© 2026 PlaylistBridge. Technical Precision curation.</div>
          <div className="flex gap-6">
            <a href="#" className="hover:text-primary transition-colors">Privacy Policy</a>
            <a href="#" className="hover:text-primary transition-colors">Terms of Service</a>
            <a href="#" className="hover:text-primary transition-colors">Support Desk</a>
          </div>
        </div>
      </footer>

    </div>
  );
}
