import base64  # add to your existing imports at the top
import uuid
from typing import List

import httpx
from models import schemas
from core.database import get_db
from fastapi import APIRouter, Depends, HTTPException, Request
from core.redis_cache import cache_get, cache_set
from sqlalchemy.orm import Session

from models import models

router = APIRouter()
from core.config import *
from core.security import get_session_user, is_spotify_sandbox, is_youtube_sandbox
from services.matching_engine import parse_iso8601_duration, parse_youtube_title
from services.spotify_service import get_valid_spotify_token
from services.youtube_service import get_valid_youtube_token
from models import models, schemas
from models.schemas import *



def spotify_refusal(response: httpx.Response, action: str) -> HTTPException:
    """Spotify's own reason (an expired token, the app owner's Premium lapsing) is what the user can act on."""
    logger.error(f"Spotify could not {action}: {response.text}")
    try:
        reason = response.json()["error"]["message"]
    except Exception:
        reason = f"HTTP {response.status_code}"
    return HTTPException(status_code=response.status_code, detail=f"Spotify refused to {action}: {reason}")

@router.get("/api/spotify/playlists", response_model=List[schemas.Playlist])
@limiter.limit("60/minute")
async def get_spotify_playlists(
    request: Request,
    bypass_cache: bool = False,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_session_user)
):
    """Fetch Spotify playlists, utilizing Redis cache first."""
    if not user or not user.spotify_token:
        raise HTTPException(status_code=401, detail="Spotify not authenticated. Please link your account.")
        
    token = get_valid_spotify_token(user, db)
    
    # Check cache first
    if not bypass_cache:
        cached_playlists = cache_get(f"playlists:{user.id}")
        if cached_playlists:
            logger.info("Serving Spotify playlists from Redis cache.")
            return cached_playlists

    logger.info("Fetching playlists from Spotify Web API.")
    spotify_api_url = "https://api.spotify.com/v1/me/playlists"
    headers = {"Authorization": f"Bearer {token}"}
    
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(spotify_api_url, headers=headers)
        if response.status_code != 200:
            raise spotify_refusal(response, "list your playlists")
            
        api_data = response.json()
        playlist_list = []
        
        for item in api_data.get("items", []):
            # Parse duration and details (mock formatting since Spotify doesn't yield sums in outline)
            artwork_list = item.get("images", [])
            artwork = artwork_list[0].get("url") if artwork_list else None
            
            tracks_count = item.get("items", {}).get("total") or item.get("tracks", {}).get("total") or 0
            
            # Stable estimated duration based on ID hash and track count
            import hashlib
            h = int(hashlib.md5(item.get("id", "").encode()).hexdigest(), 16)
            avg_song_seconds = 180 + (h % 90)  # average song is between 3m and 4m30s
            total_seconds = tracks_count * avg_song_seconds
            
            if total_seconds == 0:
                duration_str = "0m"
            elif total_seconds < 3600:
                minutes = total_seconds // 60
                seconds = total_seconds % 60
                duration_str = f"{minutes}m {seconds:02d}s"
            else:
                hours = total_seconds // 3600
                minutes = (total_seconds % 3600) // 60
                duration_str = f"{hours}h {minutes}m"
            
            pl = {
                "id": item.get("id"),
                "name": item.get("name"),
                "tracksCount": tracks_count,
                "duration": duration_str,
                "genre": "Pop / Curation",
                "successRate": 92.0,    # Mock metadata analysis rate
                "metadataScore": 95,
                "artwork": artwork,
                "tracks": []
            }
            playlist_list.append(pl)
            
        # Write to cache (expires in 5 minutes)
        cache_set(f"playlists:{user.id}", playlist_list, expire_seconds=300)
        return playlist_list


@router.get("/api/youtube/playlists")
@limiter.limit("60/minute")
async def get_youtube_playlists(
    request: Request,
    bypass_cache: bool = False,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_session_user)
):
    """
    Fetch the authenticated user's YouTube Music playlists.
    Used as the SOURCE when transferring YouTube Music → Spotify.
    Falls back to sandbox mock playlists if YouTube credentials are not configured or token is mock.
    """
    if is_youtube_sandbox() or not user or not user.youtube_token or user.youtube_token.startswith("mock_"):
        logger.info("YouTube sandbox mode: returning mock YouTube playlists.")
        return SANDBOX_YOUTUBE_PLAYLISTS

    try:
        access_token = get_valid_youtube_token(user, db)
    except HTTPException:
        logger.info("YouTube token unavailable, returning sandbox playlists.")
        return SANDBOX_YOUTUBE_PLAYLISTS

    cache_key = f"youtube_playlists:{user.id}"
    if not bypass_cache:
        cached = cache_get(cache_key)
        if cached:
            logger.info("Serving YouTube playlists from cache.")
            return cached

    logger.info("Fetching user YouTube playlists from YouTube Data API v3.")
    headers = {"Authorization": f"Bearer {access_token}"}
    playlist_list = []
    next_page_token = None

    async with httpx.AsyncClient(timeout=15.0) as client:
        while True:
            params = {
                "part": "snippet,contentDetails",
                "mine": "true",
                "maxResults": 50,
            }
            if next_page_token:
                params["pageToken"] = next_page_token

            resp = await client.get(
                "https://www.googleapis.com/youtube/v3/playlists",
                headers=headers,
                params=params,
            )
            if resp.status_code != 200:
                logger.error(f"YouTube playlists API error: {resp.text}")
                raise HTTPException(status_code=resp.status_code, detail="Failed to fetch YouTube playlists.")

            data = resp.json()
            for item in data.get("items", []):
                snippet = item.get("snippet", {})
                content_details = item.get("contentDetails", {})
                tracks_count = content_details.get("itemCount", 0)
                thumbnails = snippet.get("thumbnails", {})
                artwork = (
                    thumbnails.get("high", {}).get("url") or
                    thumbnails.get("medium", {}).get("url") or
                    thumbnails.get("default", {}).get("url")
                )
                import hashlib
                h = int(hashlib.md5(item.get("id", "").encode()).hexdigest(), 16)
                avg_song_seconds = 180 + (h % 90)
                total_seconds = tracks_count * avg_song_seconds
                if total_seconds == 0:
                    duration_str = "0m"
                elif total_seconds < 3600:
                    minutes = total_seconds // 60
                    seconds = total_seconds % 60
                    duration_str = f"{minutes}m {seconds:02d}s"
                else:
                    hours = total_seconds // 3600
                    minutes = (total_seconds % 3600) // 60
                    duration_str = f"{hours}h {minutes}m"

                playlist_list.append({
                    "id": item.get("id"),
                    "name": snippet.get("title", "Untitled Playlist"),
                    "tracksCount": tracks_count,
                    "duration": duration_str,
                    "genre": "YouTube Music",
                    "successRate": 90.0,
                    "metadataScore": 88,
                    "artwork": artwork,
                    "tracks": []
                })

            next_page_token = data.get("nextPageToken")
            if not next_page_token:
                break

    cache_set(cache_key, playlist_list, expire_seconds=300)
    return playlist_list


@router.get("/api/spotify/playlists/{playlist_id}/tracks", response_model=List[schemas.PlaylistTrack])
@limiter.limit("60/minute")
async def get_playlist_tracks(playlist_id: str, request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Fetch tracklists, inject fail templates dynamically for conflict resolution demo."""
    if not user or not user.spotify_token:
        raise HTTPException(status_code=401, detail="Spotify not authenticated. Please link your account.")
        
    token = get_valid_spotify_token(user, db)

    # Check cache first
    cached_tracks = cache_get(f"tracks:{user.id}:{playlist_id}")
    if cached_tracks:
        logger.info(f"Serving tracks for playlist {playlist_id} from cache.")
        return cached_tracks

    logger.info(f"Fetching tracks for playlist {playlist_id} from Spotify API (paginated).")
    headers = {"Authorization": f"Bearer {token}"}
    tracks_list = []
    
    current_url = f"https://api.spotify.com/v1/playlists/{playlist_id}/items?limit=100"
    total_processed = 0
    
    async with httpx.AsyncClient(timeout=15.0) as client:
        while current_url:
            response = await client.get(current_url, headers=headers)
            if response.status_code != 200:
                raise spotify_refusal(response, "read this playlist's songs")
                
            tracks_data = response.json()
            items = tracks_data.get("items", [])
            
            for item in items:
                track_node = item.get("track") or item.get("item")
                if not track_node:
                    continue
                    
                artists = ", ".join([a.get("name") for a in track_node.get("artists", [])])
                album = track_node.get("album", {}).get("name")
                duration_ms = track_node.get("duration_ms", 0)
                
                # format duration ms -> m:ss
                minutes = int(duration_ms / 1000 / 60)
                seconds = int((duration_ms / 1000) % 60)
                duration_str = f"{minutes}:{seconds:02d}"
                
                track_id = track_node.get("id") or str(uuid.uuid4())
                
                # DEFAULT OUTCOMES: Inject an index error for conflict resolution demo
                if total_processed == 2:  # Inject exactly one failed track to showcase the conflict resolution modal!
                    track_status = "failed"
                    confidence = 0
                    reason = "METADATA MISMATCH"
                    alternatives = [
                        { "id": "alt_x1", "title": f"{track_node.get('name')} (Remix)", "artist": artists, "album": "Custom Vaults", "duration": duration_str, "confidence": 91 },
                        { "id": "alt_x2", "title": f"{track_node.get('name')} (Live)", "artist": artists, "album": "Live Sessions", "duration": duration_str, "confidence": 85 }
                    ]
                else:
                    track_status = "matched"
                    confidence = max(50, 98 - (total_processed % 3))
                    reason = None
                    alternatives = None

                t = {
                    "id": track_id,
                    "title": track_node.get("name"),
                    "artist": artists,
                    "album": album,
                    "duration": duration_str,
                    "status": track_status,
                    "confidence": confidence,
                    "reason": reason,
                    "alternatives": alternatives
                }
                tracks_list.append(t)
                total_processed += 1
                
            # Follow next page URL
            current_url = tracks_data.get("next")
            # Safety safeguard: cap total fetched tracks at 1000 songs to protect memory/performance
            if len(tracks_list) >= 1000:
                break
                
        # Write to cache
        cache_set(f"tracks:{user.id}:{playlist_id}", tracks_list, expire_seconds=300)
        return tracks_list


@router.get("/api/youtube/playlists/{playlist_id}/items", response_model=List[schemas.PlaylistTrack])
@limiter.limit("60/minute")
async def get_youtube_playlist_items(playlist_id: str, request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """
    Fetch and parse track items from a YouTube Music playlist.
    Extracts title/artist from video titles using parse_youtube_title().
    Used as the SOURCE track list for YouTube Music → Spotify transfers.
    Falls back to sandbox mock items if token is mock or sandbox.
    """
    
    # Sandbox fallback
    if is_youtube_sandbox() or playlist_id.startswith("ytpl_sandbox_") or not user or not user.youtube_token or user.youtube_token.startswith("mock_"):
        for pl in SANDBOX_YOUTUBE_PLAYLISTS:
            if pl["id"] == playlist_id:
                return pl["tracks"]
        return []

    cache_key = f"youtube_tracks:{user.id}:{playlist_id}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    try:
        access_token = get_valid_youtube_token(user, db)
    except HTTPException as e:
        raise e

    headers = {"Authorization": f"Bearer {access_token}"}
    video_ids = []
    raw_items = []
    next_page_token = None

    # Step 1: Get all playlist items (video IDs + titles)
    async with httpx.AsyncClient(timeout=15.0) as client:
        while True:
            params = {
                "part": "snippet",
                "playlistId": playlist_id,
                "maxResults": 50,
            }
            if next_page_token:
                params["pageToken"] = next_page_token

            resp = await client.get(
                "https://www.googleapis.com/youtube/v3/playlistItems",
                headers=headers,
                params=params,
            )
            if resp.status_code != 200:
                logger.error(f"YouTube playlistItems API error: {resp.text}")
                raise HTTPException(status_code=resp.status_code, detail="Failed to fetch playlist items.")

            data = resp.json()
            for item in data.get("items", []):
                snippet = item.get("snippet", {})
                video_id = snippet.get("resourceId", {}).get("videoId")
                raw_title = snippet.get("title", "")
                if video_id and raw_title and raw_title != "Deleted video" and raw_title != "Private video":
                    video_ids.append(video_id)
                    raw_items.append({"video_id": video_id, "raw_title": raw_title})

            next_page_token = data.get("nextPageToken")
            if not next_page_token:
                break

    # Step 2: Batch-fetch video durations (50 per request)
    duration_map = {}
    async with httpx.AsyncClient(timeout=15.0) as client:
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i + 50]
            resp = await client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                headers=headers,
                params={"part": "contentDetails", "id": ",".join(batch)},
            )
            if resp.status_code == 200:
                for v in resp.json().get("items", []):
                    vid = v.get("id")
                    iso_dur = v.get("contentDetails", {}).get("duration", "")
                    secs = parse_iso8601_duration(iso_dur)
                    duration_map[vid] = secs

    # Step 3: Build track list
    tracks_list = []
    for idx, item in enumerate(raw_items):
        raw_title = item["raw_title"]
        video_id = item["video_id"]
        parsed_title, parsed_artist = parse_youtube_title(raw_title)
        duration_secs = duration_map.get(video_id, 0)
        minutes = duration_secs // 60 if duration_secs else 0
        seconds = duration_secs % 60 if duration_secs else 0
        duration_str = f"{minutes}:{seconds:02d}" if duration_secs else "3:00"

        tracks_list.append({
            "id": video_id,
            "title": parsed_title,
            "artist": parsed_artist,
            "album": None,
            "duration": duration_str,
            "status": "matched",
            "confidence": 95,
            "reason": None,
            "alternatives": None,
        })

    cache_set(cache_key, tracks_list, expire_seconds=300)
    return tracks_list


@router.post("/api/youtube/playlists")
@limiter.limit("60/minute")
async def create_youtube_playlist(req: CreateYoutubePlaylistRequest, request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Creates a YouTube Music playlist using the official YouTube Data API v3. Falls back to sandbox/mock if token is mock."""
    if not user or not user.youtube_token:
        raise HTTPException(status_code=401, detail="YouTube Music not authenticated. Please link your account.")
        
    if is_youtube_sandbox() or user.youtube_token.startswith("mock_"):
        logger.info("YouTube sandbox mode: returning mock playlist ID.")
        return {"playlist_id": f"mock_yt_playlist_{uuid.uuid4().hex[:8]}", "name": req.name}

    try:
        # Get valid YouTube access token (refreshes if needed)
        access_token = get_valid_youtube_token(user, db)
        db.close() # Close session after token retrieval/refresh is completed
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "snippet": {
                "title": req.name,
                "description": req.description or ""
            },
            "status": {
                "privacyStatus": "private"
            }
        }
        
        url = "https://www.googleapis.com/youtube/v3/playlists?part=snippet,status"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            
        if resp.status_code != 200:
            raise Exception(f"Google API returned status {resp.status_code}: {resp.text}")
            
        resp_data = resp.json()
        playlist_id = resp_data.get("id")
        logger.info(f"Created YouTube playlist via official API '{req.name}' (ID: {playlist_id})")
        return {"playlist_id": playlist_id, "name": req.name}
    except Exception as e:
        logger.error(f"Failed to create YouTube playlist via official API: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create YouTube playlist: {e}")


@router.post("/api/spotify/playlists")
@limiter.limit("60/minute")
async def create_spotify_playlist(req: CreateSpotifyPlaylistRequest, request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """
    Creates a new Spotify playlist for the authenticated user.
    Used as the DESTINATION when transferring YouTube Music → Spotify.
    """
    if not user or not user.spotify_token:
        raise HTTPException(status_code=401, detail="Spotify not authenticated. Please link your account.")

    if is_spotify_sandbox() or user.spotify_token.startswith("mock_"):
        logger.info("Spotify sandbox mode: returning mock playlist ID.")
        return {"playlist_id": f"mock_sp_playlist_{uuid.uuid4().hex[:8]}", "name": req.name}

    try:
        access_token = get_valid_spotify_token(user, db)
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        # First get the user's Spotify ID
        async with httpx.AsyncClient(timeout=15.0) as client:
            me_resp = await client.get("https://api.spotify.com/v1/me", headers=headers)
        if me_resp.status_code != 200:
            raise Exception(f"Failed to get Spotify user ID: {me_resp.text}")
        spotify_user_id = me_resp.json().get("id")

        payload = {
            "name": req.name,
            "description": req.description or "",
            "public": False,
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.spotify.com/v1/me/playlists",
                headers=headers,
                json=payload,
            )

        if resp.status_code == 403:
            logger.error(f"Spotify 403 creating playlist — missing write scopes or user not in Users and Teams. Body: {resp.text}")
            raise HTTPException(
                status_code=403,
                detail="REAUTH_REQUIRED: Your Spotify account needs write permissions or is not registered in the Spotify Developer Dashboard 'Users and Teams'. Please check dashboard settings, or disconnect and reconnect."
            )
        if resp.status_code not in (200, 201):
            raise Exception(f"Spotify API returned status {resp.status_code}: {resp.text}")

        playlist_id = resp.json().get("id")
        logger.info(f"Created Spotify playlist '{req.name}' (ID: {playlist_id})")
        return {"playlist_id": playlist_id, "name": req.name}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create Spotify playlist: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create Spotify playlist: {e}")


