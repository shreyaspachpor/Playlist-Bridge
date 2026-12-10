import asyncio
import re
import uuid
from typing import List, Optional

from core import database
import httpx
from models import schemas
from core.database import get_db
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, joinedload

from models import models

router = APIRouter()
from core.config import *
from core.security import get_session_user, is_spotify_sandbox, is_youtube_sandbox
from services.matching_engine import calculate_match_score, parse_duration_to_seconds
from services.spotify_service import get_valid_spotify_token
from services.youtube_service import get_valid_youtube_token
from models import models, schemas
from models.schemas import *


@router.post("/api/youtube/match-track")
@limiter.limit("60/minute")
async def match_and_add_track(req: MatchTrackRequest, request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Searches YouTube for a track, calculates match score, adds to playlist if high confidence. Handles mock authentication."""
    if not user or not user.youtube_token:
        raise HTTPException(status_code=401, detail="YouTube Music not authenticated. Please link your account.")
            
    if is_youtube_sandbox() or user.youtube_token.startswith("mock_"):
        import random
        confidence = random.randint(85, 99)
        return {
            "status": "matched",
            "confidence": confidence,
            "reason": None,
            "alternatives": None,
            "youtube_video_id": f"mock_video_{uuid.uuid4().hex[:8]}"
        }

    try:
        # Get valid YouTube access token (refreshes if needed)
        access_token = get_valid_youtube_token(user, db)
        db.close() # Close session after token retrieval/refresh is completed
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        from ytmusicapi import YTMusic
        query = f"{req.title} {req.artist}"
        logger.info(f"Searching YouTube Music via ytmusicapi for query: '{query}'")

        def search_ytmusic():
            yt = YTMusic() # Unauthenticated to search YouTube Music catalog without 400 Bad Request
            try:
                found = yt.search(query, filter="songs")
            except Exception:
                found = []
            if not found:
                try:
                    found = [r for r in yt.search(query) if r.get("resultType") in ["song", "video"]]
                except Exception:
                    found = []
            return found

        # ytmusicapi is blocking; run it off the event loop so one search doesn't stall every other request
        results = await asyncio.to_thread(search_ytmusic)
                
        if not results:
            return {
                "status": "failed",
                "confidence": 0,
                "reason": "METADATA MISMATCH",
                "alternatives": [],
                "youtube_video_id": None
            }
            
        q_seconds = parse_duration_to_seconds(req.duration)
        evaluated_results = []
        for r in results[:5]:
            res_title = r.get("title", "")
            res_artists = ", ".join([a.get("name", "") for a in r.get("artists", [])])
            
            res_seconds = r.get("duration_seconds")
            if res_seconds is None:
                res_seconds = parse_duration_to_seconds(r.get("duration"))
                
            res_duration_str = r.get("duration") or (f"{res_seconds // 60}:{res_seconds % 60:02d}" if res_seconds else req.duration or "3:00")
            
            score = calculate_match_score(
                q_title=req.title,
                q_artist=req.artist,
                r_title=res_title,
                r_artist=res_artists,
                q_duration_sec=q_seconds,
                r_duration_sec=res_seconds
            )
            
            evaluated_results.append({
                "id": r.get("videoId"),
                "title": res_title,
                "artist": res_artists,
                "album": r.get("album", {}).get("name") if r.get("album") else None,
                "duration": res_duration_str,
                "confidence": score
            })
            
        evaluated_results.sort(key=lambda x: x["confidence"], reverse=True)
        top_match = evaluated_results[0]
        
        if top_match["confidence"] >= 75:
            video_id = top_match["id"]
            
            # 4. Insert track into playlist
            add_payload = {
                "snippet": {
                    "playlistId": req.playlist_id,
                    "resourceId": {
                        "kind": "youtube#video",
                        "videoId": video_id
                    }
                }
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                add_resp = await client.post(
                    "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet",
                    headers=headers,
                    json=add_payload
                )
            if add_resp.status_code != 200:
                logger.error(f"Failed to add track to YouTube playlist via official API: {add_resp.text}")
                
            logger.info(f"Added video '{top_match['title']}' ({video_id}) to playlist {req.playlist_id} via official API")
            return {
                "status": "matched",
                "confidence": top_match["confidence"],
                "reason": None,
                "alternatives": None,
                "youtube_video_id": video_id
            }
        else:
            return {
                "status": "failed",
                "confidence": top_match["confidence"],
                "reason": "METADATA MISMATCH",
                "alternatives": evaluated_results,
                "youtube_video_id": None
            }
            
    except Exception as e:
        logger.error(f"Error in YouTube matching endpoint: {e}")
        return {
            "status": "failed",
            "confidence": 0,
            "reason": "METADATA MISMATCH",
            "alternatives": [],
            "youtube_video_id": None
        }


@router.post("/api/spotify/match-track")
@limiter.limit("60/minute")
async def match_and_add_spotify_track(req: MatchSpotifyTrackRequest, request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """
    Searches Spotify for a track, scores candidates using the existing calculate_match_score(),
    and adds the best match to the destination Spotify playlist.
    Used for YouTube Music → Spotify transfers.
    """
    if not user or not user.spotify_token:
        raise HTTPException(status_code=401, detail="Spotify not authenticated. Please link your account.")

    # Sandbox fallback
    if is_spotify_sandbox() or user.spotify_token.startswith("mock_") or req.playlist_id.startswith("mock_sp_playlist_"):
        import random
        confidence = random.randint(85, 99)
        return {
            "status": "matched",
            "confidence": confidence,
            "reason": None,
            "alternatives": None,
            "spotify_track_id": f"mock_track_{uuid.uuid4().hex[:8]}"
        }

    try:
        access_token = get_valid_spotify_token(user, db)
        headers = {"Authorization": f"Bearer {access_token}"}

        # Clean track title of common noise prefixes/suffixes before searching
        clean_title = req.title.strip()
        noise_patterns = [
            r"\s*\(Official.*?\)", r"\s*\[Official.*?\]",
            r"\s*\(Audio.*?\)", r"\s*\[Audio.*?\]",
            r"\s*\(Video.*?\)", r"\s*\[Video.*?\]",
            r"video\s*song", r"lyric\s*video", r"official\s*video", r"official\s*audio"
        ]
        for pat in noise_patterns:
            clean_title = re.sub(pat, "", clean_title, flags=re.IGNORECASE).strip()
        
        # Replace hyphens and special punctuation with spaces to bypass spelling differences (e.g. Jashn-E-Bahaaraa -> Jashn E Bahaaraa)
        clean_title = re.sub(r'[-–—_.]', ' ', clean_title)
        clean_title = " ".join(clean_title.split())  # normalize spacing

        # Build a broad search query to let Spotify's search engine resolve naming mismatches
        # Structured queries like track:X artist:Y are too strict when YouTube artist names are actors
        search_query = f"{clean_title} {req.artist}"
        # Strip actor noise or common comma splits to search for the primary artist/title
        if "," in req.artist:
            primary_artist = req.artist.split(",")[0].strip()
            search_query = f"{clean_title} {primary_artist}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            search_resp = await client.get(
                "https://api.spotify.com/v1/search",
                headers=headers,
                params={"q": search_query, "type": "track", "limit": 5},
            )

        results = []
        if search_resp.status_code == 200:
            search_data = search_resp.json()
            results = search_data.get("tracks", {}).get("items", [])

        # Fallback keyword search if main search returned no results
        if not results:
            fallback_query = clean_title.strip()
            logger.info(f"Main Spotify search returned zero results. Retrying with broad fallback query: '{fallback_query}'")
            async with httpx.AsyncClient(timeout=15.0) as client:
                search_resp = await client.get(
                    "https://api.spotify.com/v1/search",
                    headers=headers,
                    params={"q": fallback_query, "type": "track", "limit": 10},
                )
                if search_resp.status_code == 200:
                    results = search_resp.json().get("tracks", {}).get("items", [])

        if not results:
            logger.info(f"No Spotify results found after fallback for: {req.title} - {req.artist}")
            return {"status": "failed", "confidence": 0, "reason": "METADATA MISMATCH", "alternatives": [], "spotify_track_id": None}

        q_seconds = parse_duration_to_seconds(req.duration)
        evaluated_results = []

        for r in results[:10]:
            res_title = r.get("name", "")
            res_artists = ", ".join([a.get("name", "") for a in r.get("artists", [])])
            duration_ms = r.get("duration_ms", 0)
            res_seconds = int(duration_ms / 1000) if duration_ms else None
            minutes = int(duration_ms / 1000 / 60) if duration_ms else 0
            seconds_part = int((duration_ms / 1000) % 60) if duration_ms else 0
            res_duration_str = f"{minutes}:{seconds_part:02d}"

            score = calculate_match_score(
                q_title=clean_title,
                q_artist=req.artist,
                r_title=res_title,
                r_artist=res_artists,
                q_duration_sec=q_seconds,
                r_duration_sec=res_seconds
            )

            evaluated_results.append({
                "id": r.get("uri"),  # Spotify URI for adding to playlist
                "title": res_title,
                "artist": res_artists,
                "album": r.get("album", {}).get("name"),
                "duration": res_duration_str,
                "confidence": score,
            })

        # Sort locally first to see if we have a high confidence match (>= 75%)
        evaluated_results.sort(key=lambda x: x["confidence"], reverse=True)
        
        top_match = evaluated_results[0]

        if top_match["confidence"] >= 75:
            track_uri = top_match["id"]

            # Add track to Spotify playlist
            async with httpx.AsyncClient(timeout=15.0) as client:
                add_resp = await client.post(
                    f"https://api.spotify.com/v1/playlists/{req.playlist_id}/items",
                    headers={**headers, "Content-Type": "application/json"},
                    json={"uris": [track_uri]},
                )
            if add_resp.status_code not in (200, 201):
                logger.error(f"Failed to add track to Spotify playlist: {add_resp.text}")

            logger.info(f"Added Spotify track '{top_match['title']}' to playlist {req.playlist_id}")
            return {
                "status": "matched",
                "confidence": top_match["confidence"],
                "reason": None,
                "alternatives": None,
                "spotify_track_id": track_uri,
            }
        else:
            return {
                "status": "failed",
                "confidence": top_match["confidence"],
                "reason": "METADATA MISMATCH",
                "alternatives": evaluated_results,
                "spotify_track_id": None,
            }

    except Exception as e:
        logger.error(f"Error in Spotify match-track endpoint: {e}")
        return {"status": "failed", "confidence": 0, "reason": "METADATA MISMATCH", "alternatives": [], "spotify_track_id": None}


@router.get("/api/search")
@limiter.limit("60/minute")
async def search_platform_tracks(
    request: Request,
    query: str = Query(...),
    platform: str = Query(...),  # "spotify" or "youtube"
    db: Session = Depends(get_db),
    user: models.User = Depends(get_session_user)
):
    """Search tracks on Spotify or YouTube Music to resolve match conflicts."""
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    
    query = query.strip()
    if not query:
        return []

    logger.info(f"User {user.id} searching for '{query}' on platform: {platform}")

    platform_lower = platform.lower()
    if "spotify" in platform_lower:
        if not user.spotify_token:
            raise HTTPException(status_code=400, detail="Spotify not linked.")
        try:
            access_token = get_valid_spotify_token(user, db)
            headers = {"Authorization": f"Bearer {access_token}"}
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://api.spotify.com/v1/search",
                    headers=headers,
                    params={"q": query, "type": "track", "limit": 5}
                )
            if resp.status_code != 200:
                logger.error(f"Spotify search failed: {resp.text}")
                return []
            
            data = resp.json()
            tracks = data.get("tracks", {}).get("items", [])
            results = []
            for t in tracks:
                duration_ms = t.get("duration_ms", 0)
                mins = duration_ms // 60000
                secs = (duration_ms % 60000) // 1000
                duration_str = f"{mins}:{secs:02d}"
                results.append({
                    "id": t.get("uri"),  # Spotify URI
                    "title": t.get("name"),
                    "artist": ", ".join([a.get("name") for a in t.get("artists", [])]),
                    "album": t.get("album", {}).get("name"),
                    "duration": duration_str,
                    "confidence": 100
                })
            return results
        except Exception as err:
            logger.error(f"Failed Spotify search: {err}")
            return []

    elif "youtube" in platform_lower:
        # Check if sandbox mode (or no token)
        if not user.youtube_token or user.youtube_token.startswith("mock_"):
            # Mock results for Sandbox mode
            return [
                { "id": f"mock_yt_vid_{i}", "title": f"{query} (Option {i})", "artist": "Various Artists", "album": "Sandbox Album", "duration": "3:30", "confidence": 100 }
                for i in range(1, 4)
            ]
        try:
            access_token = get_valid_youtube_token(user, db)
            headers = {"Authorization": f"Bearer {access_token}"}
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://www.googleapis.com/youtube/v3/search",
                    headers=headers,
                    params={
                        "part": "snippet",
                        "q": query,
                        "type": "video",
                        "videoCategoryId": "10",  # Music category
                        "maxResults": 5
                    }
                )
            if resp.status_code != 200:
                logger.error(f"YouTube search failed: {resp.text}")
                return []
            
            data = resp.json()
            items = data.get("items", [])
            results = []
            for item in items:
                video_id = item.get("id", {}).get("videoId")
                if not video_id:
                    continue
                snippet = item.get("snippet", {})
                results.append({
                    "id": video_id,
                    "title": snippet.get("title"),
                    "artist": snippet.get("channelTitle"),
                    "album": "YouTube Music",
                    "duration": "N/A",
                    "confidence": 100
                })
            return results
        except Exception as err:
            logger.error(f"Failed YouTube search: {err}")
            return []
    else:
        raise HTTPException(status_code=400, detail="Invalid platform.")


@router.get("/api/history", response_model=List[schemas.TransferHistory])
@limiter.limit("60/minute")
def get_migration_history(request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Fetch previous migration records from database."""
    histories = db.query(models.TransferHistory).filter(models.TransferHistory.user_id == user.id).order_by(models.TransferHistory.id.desc()).all()
    return histories


@router.delete("/api/history")
@limiter.limit("60/minute")
def clear_migration_history(request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Delete all migration history records and associated track records from database."""
    logger.info("Clearing all migration history records from database.")
    try:
        history_ids = [h.id for h in db.query(models.TransferHistory).filter(models.TransferHistory.user_id == user.id).all()]
        db.query(models.TrackRecord).filter(models.TrackRecord.transfer_id.in_(history_ids)).delete(synchronize_session=False)
        db.query(models.TransferHistory).filter(models.TransferHistory.user_id == user.id).delete(synchronize_session=False)
        db.commit()
        return {"success": True, "message": "Migration logs cleared successfully."}
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to clear migration history: {e}")
        raise HTTPException(status_code=500, detail="Failed to clear migration logs.")


@router.post("/api/history", response_model=schemas.TransferHistory)
@limiter.limit("60/minute")
def save_migration_record(history: schemas.TransferHistoryCreate, request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Persist completed migration reports to PostgreSQL database."""
    logger.info(f"Saving completed migration record: {history.playlist_name}")
    
    # Save root item
    db_history = models.TransferHistory(
        id=history.id,
        user_id=user.id,
        playlist_id=history.playlist_id,
        playlist_name=history.playlist_name,
        playlist_artwork=history.playlist_artwork,
        source=history.source,
        destination=history.destination,
        total_tracks=history.total_tracks,
        matched_tracks_count=history.matched_tracks_count,
        failed_tracks_count=history.failed_tracks_count,
        accuracy=history.accuracy,
        duration=history.duration,
        date=history.date,
        status=history.status,
        youtube_playlist_id=history.youtube_playlist_id,
        spotify_playlist_id=history.spotify_playlist_id
    )
    
    db.add(db_history)
    db.commit()
    
    # Save tracks records
    for track in history.tracks:
        db_track = models.TrackRecord(
            transfer_id=history.id,
            title=track.title,
            artist=track.artist,
            album=track.album,
            duration=track.duration,
            status=track.status,
            confidence=track.confidence,
            reason=track.reason
        )
        db.add(db_track)
        
    db.commit()
    db.refresh(db_history)
    return db_history


@router.put("/api/history/{history_id}/resolve", response_model=schemas.TransferHistory)
@limiter.limit("60/minute")
async def resolve_history_track(
    history_id: str,
    request: Request,
    track_title: str = Query(...),
    alt_title: str = Query(...),
    alt_artist: str = Query(...),
    alt_album: Optional[str] = Query(None),
    alt_duration: Optional[str] = Query(None),
    alt_confidence: int = Query(99),
    youtube_playlist_id: Optional[str] = Query(None),
    youtube_video_id: Optional[str] = Query(None),
    spotify_playlist_id: Optional[str] = Query(None),
    spotify_track_uri: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_session_user)
):
    """Resolve a failed track record in history, recalculating indexes.
    Supports both YouTube Music destination (add video) and Spotify destination (add track URI).
    """
    logger.info(f"Resolving track record in history {history_id}: {track_title}")
    
    # If real YouTube playlist and video ID, add it to the YouTube Music playlist
    if youtube_playlist_id and youtube_video_id and not youtube_playlist_id.startswith("mock_") and not youtube_video_id.startswith("mock_") and not youtube_video_id.startswith("alt_"):
        try:
            access_token = get_valid_youtube_token(user, db)
            # Close db early to avoid holding connection during external API call
            db.close()
            
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            }
            
            add_payload = {
                "snippet": {
                    "playlistId": youtube_playlist_id,
                    "resourceId": {
                        "kind": "youtube#video",
                        "videoId": youtube_video_id
                    }
                }
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                add_resp = await client.post(
                    "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet",
                    headers=headers,
                    json=add_payload
                )
            if add_resp.status_code != 200:
                logger.error(f"Failed to add resolved track: {add_resp.text}")
            else:
                logger.info(f"Resolved track: Added {youtube_video_id} to YT playlist {youtube_playlist_id} via official API")
        except Exception as add_err:
            logger.error(f"Failed to add resolved track to YT playlist: {add_err}")
            if 'db' in locals():
                db.close()
            
        # Re-open database session for the transactions below
        db = database.SessionLocal()

    # If real Spotify playlist and track URI, add it to the Spotify playlist
    if spotify_playlist_id and spotify_track_uri and not spotify_playlist_id.startswith("mock_") and not spotify_track_uri.startswith("mock_") and not spotify_track_uri.startswith("alt_"):
        try:
            access_token = get_valid_spotify_token(user, db)
            db.close()
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                add_resp = await client.post(
                    f"https://api.spotify.com/v1/playlists/{spotify_playlist_id}/items",
                    headers=headers,
                    json={"uris": [spotify_track_uri]}
                )
            if add_resp.status_code not in (200, 201):
                logger.error(f"Failed to add resolved track to Spotify: {add_resp.text}")
            else:
                logger.info(f"Resolved track: Added {spotify_track_uri} to Spotify playlist {spotify_playlist_id}")
        except Exception as add_err:
            logger.error(f"Failed to add resolved track to Spotify playlist: {add_err}")
            if 'db' in locals():
                db.close()

        # Re-open database session for the transactions below
        db = database.SessionLocal()

        
    try:
        from sqlalchemy import func

        # Find matching record in db with eager loading of tracks
        history = db.query(models.TransferHistory).options(joinedload(models.TransferHistory.tracks)).filter(models.TransferHistory.id == history_id, models.TransferHistory.user_id == user.id).first()
        if not history:
            raise HTTPException(status_code=404, detail="Migration history report not found.")
            
        # Find specific track (case-insensitive and whitespace-trimmed)
        track_title_stripped = track_title.strip() if track_title else ""
        track = db.query(models.TrackRecord).filter(
            models.TrackRecord.transfer_id == history_id,
            func.trim(models.TrackRecord.title).ilike(track_title_stripped),
            models.TrackRecord.status == "failed"
        ).first()
        
        if not track:
            raise HTTPException(status_code=404, detail="Failed track record matching query not found.")
            
        # Apply modifications
        track.title = alt_title
        track.artist = alt_artist
        if alt_album:
            track.album = alt_album
        if alt_duration:
            track.duration = alt_duration
        track.status = "matched"
        track.confidence = alt_confidence
        track.reason = None
        
        db.commit()
        
        # Recalculate parent history details
        tracks = db.query(models.TrackRecord).filter(models.TrackRecord.transfer_id == history_id).all()
        matched_count = len([t for t in tracks if t.status == "matched"])
        failed_count = len([t for t in tracks if t.status == "failed"])
        accuracy = int((matched_count / len(tracks)) * 100) if tracks else 100
        
        history.matched_tracks_count = matched_count
        history.failed_tracks_count = failed_count
        history.accuracy = accuracy
        
        db.commit()
        db.refresh(history)
        return history
    finally:
        db.close()


