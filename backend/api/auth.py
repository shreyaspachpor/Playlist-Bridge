import base64  # add to your existing imports at the top
import secrets
from typing import Optional

from core import database
import httpx
from core.database import get_db
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from core.redis_cache import cache_delete
from sqlalchemy.orm import Session

from models import models

router = APIRouter()
from core.config import *
from core.security import get_session_user, is_spotify_sandbox, is_youtube_sandbox
from services.spotify_service import exchange_spotify_auth_code, fetch_spotify_profile, get_valid_spotify_token
from services.youtube_service import sync_youtube_oauth_file
from models import models


@router.get("/api/auth/spotify")
@limiter.limit("10/minute")
def spotify_login(request: Request, session_id: Optional[str] = Query(None)):
    """Redirects popup window to Spotify login."""
    if is_spotify_sandbox():
        raise HTTPException(
            status_code=500,
            detail="Spotify Client credentials are not configured in backend/.env file. Please check settings."
        )
    
    # Real Spotify authorize redirect URL
    import urllib.parse
    raw_state = secrets.token_urlsafe(32)
    state = f"{session_id}:{raw_state}" if session_id else raw_state
    query = urllib.parse.urlencode({
        "client_id": SPOTIFY_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": SPOTIFY_REDIRECT_URI,
        "scope": SPOTIFY_SCOPES,
        "state": state,
        "show_dialog": "true",
    })
    spotify_url = f"https://accounts.spotify.com/authorize?{query}"
    logger.info("Redirecting to Spotify accounts authentication.")
    response = RedirectResponse(url=spotify_url)
    response.set_cookie(
        key=SPOTIFY_STATE_COOKIE,
        value=state,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=600,
    )
    return response


@router.get("/api/auth/spotify/callback-exchange")
@limiter.limit("10/minute")
async def spotify_callback_exchange(
    code: str,
    state: str,
    request: Request,
    resp: Response,          # ← kept for signature compatibility
    db: Session = Depends(get_db),
    user: models.User = Depends(get_session_user)
):
    import time
    import urllib.parse

    from fastapi.responses import RedirectResponse

    def make_error_redirect(msg: str):
        err_url = f"{SPOTIFY_REDIRECT_URI}?error={urllib.parse.quote(msg)}"
        r = RedirectResponse(url=err_url)
        r.delete_cookie(SPOTIFY_STATE_COOKIE)
        return r

    if is_spotify_sandbox():
        return make_error_redirect("Spotify Client credentials are not configured.")

    # Parse state for session_id (used to bypass cookie blocking in WebViews)
    parsed_session_id = None
    raw_state = state
    if ":" in state:
        parsed_session_id, raw_state = state.split(":", 1)

    expected_state = request.cookies.get(SPOTIFY_STATE_COOKIE)
    if expected_state:
        expected_raw_state = expected_state.split(":", 1)[1] if ":" in expected_state else expected_state
        if not secrets.compare_digest(expected_raw_state, raw_state):
            logger.error("Spotify OAuth state validation failed.")
            return make_error_redirect("Invalid state parameter (CSRF validation failed).")

    # Overwrite dependency user if session_id is encoded in state
    if parsed_session_id:
        real_user = db.query(models.User).filter(models.User.id == parsed_session_id).first()
        if real_user:
            user = real_user

    logger.info("Exchanging Spotify authentication code for access tokens.")

    try:
        token_data = await exchange_spotify_auth_code(code)
        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")
        expires_in = token_data.get("expires_in", 3600)
        granted_scope = token_data.get("scope", "")
        
        required_scopes = set(SPOTIFY_SCOPES.split())
        granted_scopes = set(granted_scope.split())
        if not required_scopes.issubset(granted_scopes):
            logger.warning("User did not grant all required Spotify scopes.")
            return make_error_redirect("You must grant all requested permissions to use Playlist Bridge.")

        # Clear playlists cache so the new user's real playlists are fetched immediately
        cache_delete(f"playlists:{user.id}")

        username = None
        profile_image = None
        try:
            profile = await fetch_spotify_profile(access_token)
            username = profile["username"]
            profile_image = profile["profile_image"]
        except httpx.RequestError as e:
            logger.warning(f"Network error fetching Spotify profile: {e}")
        except ValueError as e:
            logger.warning(str(e))

        user.spotify_token = access_token
        user.spotify_token_expires_at = int(time.time()) + expires_in
        if refresh_token:
            user.spotify_refresh_token = refresh_token
        user.spotify_username = username
        user.spotify_profile_image = profile_image
        db.commit()

        # Redirect the popup back to the frontend origin so it is same-origin
        params = {
            "token": "success",
            "username": username,
            "session_id": user.id,
        }
        if profile_image:
            params["profile_image"] = profile_image

        success_url = f"{SPOTIFY_REDIRECT_URI}?{urllib.parse.urlencode(params)}"
        redirect_resp = RedirectResponse(url=success_url)
        redirect_resp.delete_cookie(SPOTIFY_STATE_COOKIE)
        return redirect_resp

    except httpx.RequestError as e:
        logger.error(f"Network error during Spotify token exchange: {e}")
        return make_error_redirect("Token exchange network error.")
    except ValueError as e:
        logger.error(str(e))
        return make_error_redirect("Token exchange failed.")
    except Exception as e:
        import traceback
        logger.error(f"Unexpected error during callback exchange: {e}\n{traceback.format_exc()}")
        return make_error_redirect("An unexpected error occurred during authentication.")


@router.get("/api/auth/session")
@limiter.limit("10/minute")
def get_auth_session(request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Checks if the user session is active and which services are linked."""
    spotify_connected = False
    if user and user.spotify_token:
        if not user.spotify_token.startswith("mock_") or is_spotify_sandbox():
            try:
                if not user.spotify_token.startswith("mock_"):
                    get_valid_spotify_token(user, db)
                spotify_connected = True
            except Exception:
                spotify_connected = False
        
    youtube_connected = False
    if user and user.youtube_token:
        if not user.youtube_token.startswith("mock_") or is_youtube_sandbox():
            youtube_connected = True
        
    return {
        "valid": True,
        "session_id": user.id if user else None,
        "spotify_connected": spotify_connected,
        "youtube_connected": youtube_connected,
        "username": user.spotify_username if user else None,
        "profile_image": user.spotify_profile_image if user else None
    }


@router.get("/api/auth/me")
@limiter.limit("10/minute")
async def get_current_user(request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """
    Check if the current session user has a valid Spotify token.
    Automatically refreshes the token behind the scenes if expired or invalid.
    """
    token = None
    if user and user.spotify_token:
        token = user.spotify_token
            
    if not token or token.startswith("mock_"):
        # If no real token is available, we are not connected
        return {"connected": False, "username": None, "profile_image": None}

    # Verify if the token is valid by hitting Spotify /me
    import httpx
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            resp = await client.get(
                "https://api.spotify.com/v1/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            is_valid = (resp.status_code == 200)
        except Exception as e:
            logger.warning(f"Error checking Spotify token: {e}")
            is_valid = False

    if is_valid:
        data = resp.json()
        display_name = data.get("display_name") or data.get("id")
        images = data.get("images", [])
        profile_image = images[0].get("url") if (images and len(images) > 0) else None
        
        # Save profile info to DB
        user.spotify_username = display_name
        user.spotify_profile_image = profile_image
        if not user.spotify_token:
            user.spotify_token = token
        db.commit()
            
        return {
            "connected": True,
            "username": display_name,
            "profile_image": profile_image,
            "token": token
        }

    # Token is invalid or expired. Try auto-refresh using stored refresh token.
    if user and user.spotify_refresh_token and not user.spotify_refresh_token.startswith("mock_"):
        logger.info("Spotify access token expired/invalid. Attempting auto-refresh using stored refresh token.")
        import base64
        credentials = f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}"
        encoded = base64.b64encode(credentials.encode()).decode()
        
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    "https://accounts.spotify.com/api/token",
                    headers={
                        "Authorization": f"Basic {encoded}",
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": user.spotify_refresh_token,
                    },
                )
                
            if response.status_code == 200:
                token_data = response.json()
                new_access_token = token_data["access_token"]
                new_refresh_token = token_data.get("refresh_token")
                
                import time
                user.spotify_token = new_access_token
                user.spotify_token_expires_at = int(time.time()) + token_data.get("expires_in", 3600)
                if new_refresh_token:
                    user.spotify_refresh_token = new_refresh_token
                db.commit()
                
                cache_delete(f"playlists:{user.id}")
                logger.info("Successfully auto-refreshed Spotify access token.")
                
                # Retrieve profile with new access token
                async with httpx.AsyncClient(timeout=15.0) as client:
                    me_resp = await client.get(
                        "https://api.spotify.com/v1/me",
                        headers={"Authorization": f"Bearer {new_access_token}"},
                    )
                
                if me_resp.status_code == 200:
                    me_data = me_resp.json()
                    display_name = me_data.get("display_name") or me_data.get("id")
                    images = me_data.get("images", [])
                    profile_image = images[0].get("url") if (images and len(images) > 0) else None
                    
                    user.spotify_username = display_name
                    user.spotify_profile_image = profile_image
                    db.commit()
                else:
                    display_name = user.spotify_username
                    profile_image = user.spotify_profile_image
                    
                return {
                    "connected": True,
                    "username": display_name,
                    "profile_image": profile_image,
                    "new_token": new_access_token
                }
        except Exception as e:
            logger.error(f"Error during Spotify token auto-refresh: {e}")
            
        # Refresh failed: clear invalid tokens
        user.spotify_token = None
        user.spotify_refresh_token = None
        db.commit()
        cache_delete(f"playlists:{user.id}")

    return {"connected": False, "username": None, "profile_image": None}


@router.post("/api/auth/spotify/refresh")
@limiter.limit("10/minute")
async def spotify_refresh_token_endpoint(request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """
    Uses the stored refresh_token to obtain a new Spotify access token.
    Returns { token: str }
    """
    if not user or not user.spotify_refresh_token or user.spotify_refresh_token.startswith("mock_"):
        raise HTTPException(
            status_code=401,
            detail="No refresh token stored. User must re-authenticate.",
        )

    logger.info("Refreshing Spotify access token using stored refresh token.")
    spotify_refresh_token = user.spotify_refresh_token
    db.close() # Close session early to release connection during external call

    credentials = f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}"
    encoded = base64.b64encode(credentials.encode()).decode()

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            "https://accounts.spotify.com/api/token",
            headers={
                "Authorization": f"Basic {encoded}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "refresh_token",
                "refresh_token": spotify_refresh_token,
            },
        )

    if response.status_code != 200:
        logger.error(f"Spotify token refresh failed: (status {response.status_code})")
        raise HTTPException(
            status_code=401,
            detail="Spotify token refresh failed. User must re-authenticate.",
        )

    token_data = response.json()
    new_access_token = token_data["access_token"]
    new_refresh_token = token_data.get("refresh_token")

    db = database.SessionLocal()
    try:
        db_user = db.query(models.User).filter(models.User.id == user.id).first()
        if db_user:
            db_user.spotify_token = new_access_token
            if new_refresh_token:
                db_user.spotify_refresh_token = new_refresh_token
            db.commit()
    finally:
        db.close()

    cache_delete(f"playlists:{user.id}")
    logger.info("Spotify access token refreshed and saved to database.")
    return {"token": new_access_token}


@router.post("/api/auth/spotify/logout")
@limiter.limit("10/minute")
def spotify_logout(request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """
    Clears Spotify tokens, username, and profile image from the database and invalidates playlist cache.
    Frontend should discard its local token after calling this.
    """
    if user:
        user.spotify_token = None
        user.spotify_refresh_token = None
        user.spotify_username = None
        user.spotify_profile_image = None
        db.commit()

    # Clear all cached data for this user
    cache_delete(f"playlists:{user.id}")
    logger.info(f"Spotify session cleared for user {user.id}.")

    return {"success": True, "message": "Logged out of Spotify successfully."}


@router.get("/api/auth/youtube/device-code")
@limiter.limit("10/minute")
async def youtube_device_code(request: Request):
    """Starts Google Device OAuth flow. Falls back to mock sandbox if credentials fail or are placeholder."""
    if is_youtube_sandbox():
        logger.warning("YouTube credentials are placeholders/unset. Falling back to sandbox mock auth.")
        return {
            "device_code": "mock_device_code_12345",
            "user_code": "MOCK-YT-AUTH",
            "verification_url": "https://localhost:5173/youtube-callback-mock.html",
            "expires_in": 1800,
            "interval": 3
        }

    try:
        # Real Google Device OAuth request
        logger.info("Requesting device code from Google OAuth API.")
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://oauth2.googleapis.com/device/code",
                data={
                    "client_id": YOUTUBE_CLIENT_ID,
                    "scope": "https://www.googleapis.com/auth/youtube"
                }
            )
        if resp.status_code != 200:
            logger.warning(f"Failed to get Google device code (status {resp.status_code}): {resp.text}. Falling back to sandbox mock auth.")
            return {
                "device_code": "mock_device_code_12345",
                "user_code": "MOCK-YT-AUTH",
                "verification_url": "https://localhost:5173/youtube-callback-mock.html",
                "expires_in": 1800,
                "interval": 3
            }
        
        return resp.json()
    except Exception as e:
        logger.warning(f"Exception requesting device code: {e}. Falling back to sandbox mock auth.")
        return {
            "device_code": "mock_device_code_12345",
            "user_code": "MOCK-YT-AUTH",
            "verification_url": "https://localhost:5173/youtube-callback-mock.html",
            "expires_in": 1800,
            "interval": 3
        }


@router.get("/api/auth/youtube/poll")
@limiter.limit("10/minute")
async def youtube_poll_device_code(request: Request, device_code: str, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Polls Google OAuth to check if user authorized the device code. Handles mock device code."""
    if device_code.startswith("mock_"):
        user.youtube_token = "mock_youtube_token"
        user.youtube_refresh_token = "mock_youtube_refresh_token"
        db.commit()
        sync_youtube_oauth_file(user)
        return {"success": True, "token": "mock_youtube_token"}

    # Real Google OAuth Polling
    db.close() # Close session early to release connection during external call

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": YOUTUBE_CLIENT_ID,
                "client_secret": YOUTUBE_CLIENT_SECRET,
                "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code"
            }
        )
    
    if resp.status_code != 200:
        try:
            err_data = resp.json()
            error = err_data.get("error")
            if error == "authorization_pending":
                return {"status": "pending"}
            elif error == "slow_down":
                import asyncio
                await asyncio.sleep(2)
                return {"status": "pending"}
            else:
                logger.error(f"Google polling error (status {resp.status_code}): {err_data}")
                return {"status": "error", "error": error}
        except Exception:
            logger.error(f"Google polling failed status {resp.status_code}: {resp.text}")
            return {"status": "error", "error": "unknown_failure"}

    token_data = resp.json()
    import time
    token_data["expires_at"] = int(time.time()) + token_data.get("expires_in", 3600)
    
    db = database.SessionLocal()
    try:
        db_user = db.query(models.User).filter(models.User.id == user.id).first()
        if db_user:
            # Save token string to database
            import json
            db_user.youtube_token = json.dumps(token_data)
            if "refresh_token" in token_data:
                db_user.youtube_refresh_token = token_data["refresh_token"]
            db.commit()
            
            # Write to local file for ytmusicapi
            sync_youtube_oauth_file(db_user)
    finally:
        db.close()
    
    return {"success": True, "token": token_data.get("access_token")}


@router.get("/api/auth/youtube/me")
@limiter.limit("10/minute")
def youtube_get_current_status(request: Request, user: models.User = Depends(get_session_user)):
    """Checks if YouTube Music is connected."""
    if not user or not user.youtube_token:
        return {"connected": False, "username": None}
    
    try:
        import json
        token_data = json.loads(user.youtube_token)
        return {"connected": True, "username": "YouTube Music Account"}
    except Exception:
        return {"connected": False, "username": None}


@router.post("/api/auth/youtube/logout")
@limiter.limit("10/minute")
def youtube_logout(request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Clears YouTube Music tokens from the database, deletes local oauth.json, and invalidates caches."""
    if user:
        user.youtube_token = None
        user.youtube_refresh_token = None
        db.commit()
        
    # No file operations on oauth.json in multi-user mode
            
    cache_delete(f"youtube_playlists:{user.id}")
    logger.info(f"YouTube Music session cleared for {user.id}.")
    return {"success": True, "message": "Logged out of YouTube Music successfully."}


@router.delete("/api/auth/session")
@limiter.limit("10/minute")
def delete_session(request: Request, response: Response, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Deletes the user session from database, flushes redis cache, and deletes the session cookie."""
    if user:
        # Clear redis cache for this user
        cache_delete(f"playlists:{user.id}")
        cache_delete(f"youtube_playlists:{user.id}")
        cache_delete(f"tracks:{user.id}")
        
        # Delete transfer histories manually
        histories = db.query(models.TransferHistory).filter(models.TransferHistory.user_id == user.id).all()
        history_ids = [h.id for h in histories]
        if history_ids:
            db.query(models.TrackRecord).filter(models.TrackRecord.transfer_id.in_(history_ids)).delete(synchronize_session=False)
            db.query(models.TransferHistory).filter(models.TransferHistory.user_id == user.id).delete(synchronize_session=False)
        
        # Delete user record from database
        logger.info(f"Terminating and deleting session user {user.id} from database.")
        db.delete(user)
        db.commit()
        
    response.delete_cookie("playlistbridge_session")
    return {"success": True, "message": "Session terminated successfully."}


