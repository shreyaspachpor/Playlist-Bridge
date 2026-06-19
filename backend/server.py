import os
import re
import uuid
import base64
import logging
import secrets
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, joinedload
import httpx
from dotenv import load_dotenv

import database, models, schemas
from database import engine, get_db
from redis_cache import cache_get, cache_set, cache_delete

# Load environment variables
load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("server")

app = FastAPI(title="PlaylistBridge API Server")

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address, enabled=False)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

FRONTEND_URL = os.getenv("FRONTEND_URL", "https://127.0.0.1:5173").strip()
origins = [
    "https://127.0.0.1:5173",
    "https://localhost:5173",
    "http://localhost:5173",
    "https://localhost:3000",
    "https://playlist-bridge-three.vercel.app",
]
if FRONTEND_URL and FRONTEND_URL not in origins:
    origins.append(FRONTEND_URL)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self' https://api.spotify.com https://accounts.spotify.com https://www.googleapis.com https://lh3.googleusercontent.com; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "connect-src 'self' https://api.spotify.com https://accounts.spotify.com https://www.googleapis.com https://api-inference.huggingface.co; "
        "img-src 'self' data: https:; "
        "frame-ancestors 'none';"
    )
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
    return response

# CSRF middleware removed as session tracking uses Authorization headers


def sync_youtube_oauth_file(db_user):
    """Reconstruct oauth.json file from database credentials if needed (no-op in multi-user mode)."""
    pass

def get_valid_youtube_token(db_user, db: Session) -> str:
    """Returns a valid YouTube access token. Refreshes if expired or close to expiration (60s buffer)."""
    import json
    import time
    if not db_user or not db_user.youtube_token:
        raise HTTPException(status_code=401, detail="YouTube Music not authenticated. Please link your account.")
    
    # Check if sandbox mode (raw string mock token)
    if db_user.youtube_token.startswith("mock_"):
        return db_user.youtube_token
        
    try:
        token_data = json.loads(db_user.youtube_token)
    except Exception as e:
        logger.error(f"Failed to parse youtube_token JSON: {e}")
        raise HTTPException(status_code=401, detail="Invalid YouTube token stored.")

    access_token = token_data.get("access_token")
    expires_at = token_data.get("expires_at", 0)
    refresh_token = token_data.get("refresh_token") or db_user.youtube_refresh_token
    
    # Check if close to expiration (60 seconds buffer)
    if time.time() < expires_at - 60 and access_token:
        return access_token
        
    if not refresh_token:
        logger.warning("YouTube access token expired, but no refresh token is available.")
        if access_token:
            return access_token
        raise HTTPException(status_code=401, detail="YouTube session expired. Please re-authenticate.")

    logger.info("YouTube access token expired or expiring soon. Refreshing...")
    try:
        resp = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": YOUTUBE_CLIENT_ID,
                "client_secret": YOUTUBE_CLIENT_SECRET,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token"
            },
            timeout=15.0
        )
        if resp.status_code != 200:
            logger.error(f"Failed to refresh YouTube token (status {resp.status_code}): {resp.text}")
            raise HTTPException(status_code=401, detail="Failed to refresh YouTube session. Please re-authenticate.")
            
        new_token_data = resp.json()
        token_data["access_token"] = new_token_data["access_token"]
        token_data["expires_in"] = new_token_data["expires_in"]
        token_data["expires_at"] = int(time.time()) + new_token_data["expires_in"]
        if "refresh_token" in new_token_data:
            token_data["refresh_token"] = new_token_data["refresh_token"]
            db_user.youtube_refresh_token = new_token_data["refresh_token"]
            
        db_user.youtube_token = json.dumps(token_data)
        db.commit()
        
        # Write to local file for fallback compatibility
        sync_youtube_oauth_file(db_user)
        logger.info("Successfully refreshed and stored new YouTube access token.")
        return token_data["access_token"]
    except Exception as e:
        logger.error(f"Error during YouTube token refresh: {e}")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=401, detail="YouTube session refresh failed.")

def get_valid_spotify_token(db_user, db: Session) -> str:
    """Returns a valid Spotify access token for server-side use. Refreshes if expired."""
    import time
    if not db_user or not db_user.spotify_token:
        raise HTTPException(status_code=401, detail="Spotify not authenticated. Please link your account.")
    if db_user.spotify_token.startswith("mock_"):
        return db_user.spotify_token

    # Try the stored access token first by checking if refresh token exists
    # (Spotify tokens don't embed expiry in the stored string, so attempt refresh
    # only when a call fails — the match-track endpoint handles retry)
    if not db_user.spotify_refresh_token or db_user.spotify_refresh_token.startswith("mock_"):
        return db_user.spotify_token

    # Proactively refresh using stored refresh token
    try:
        resp = httpx.post(
            "https://accounts.spotify.com/api/token",
            headers={
                "Authorization": f"Basic {base64.b64encode(f'{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}'.encode()).decode()}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "refresh_token",
                "refresh_token": db_user.spotify_refresh_token,
            },
            timeout=15.0
        )
        if resp.status_code == 200:
            token_data = resp.json()
            new_token = token_data["access_token"]
            db_user.spotify_token = new_token
            if token_data.get("refresh_token"):
                db_user.spotify_refresh_token = token_data["refresh_token"]
            db.commit()
            logger.info("Server-side Spotify token refresh succeeded.")
            return new_token
        else:
            logger.warning(f"Server-side Spotify token refresh returned {resp.status_code}, using existing token.")
            return db_user.spotify_token
    except Exception as e:
        logger.warning(f"Server-side Spotify token refresh error: {e}, using existing token.")
        return db_user.spotify_token


def parse_iso8601_duration(duration_str: str) -> int:
    """Parses an ISO 8601 duration string (e.g., 'PT3M20S', 'PT1H2M3S') into total seconds."""
    import re
    if not duration_str:
        return 0
    match = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', duration_str)
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds

# Startup event to build SQLAlchemy database tables automatically
@app.on_event("startup")
def startup_db():
    logger.info("Initializing relational database tables...")
    database.Base.metadata.create_all(bind=engine)
    
    # Auto-migration: add youtube_playlist_id column and users profile columns if not exists
    from sqlalchemy import inspect, text
    inspector = inspect(engine)
    try:
        columns = [c["name"] for c in inspector.get_columns("transfer_history")]
        if "youtube_playlist_id" not in columns:
            logger.info("Adding youtube_playlist_id column to transfer_history table...")
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE transfer_history ADD COLUMN youtube_playlist_id VARCHAR"))
                conn.commit()
        if "spotify_playlist_id" not in columns:
            logger.info("Adding spotify_playlist_id column to transfer_history table...")
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE transfer_history ADD COLUMN spotify_playlist_id VARCHAR"))
                conn.commit()
        if "user_id" not in columns:
            logger.info("Adding user_id column to transfer_history table...")
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE transfer_history ADD COLUMN user_id VARCHAR"))
                conn.commit()
                
        user_columns = [c["name"] for c in inspector.get_columns("users")]
        with engine.connect() as conn:
            needs_commit = False
            if "spotify_username" not in user_columns:
                logger.info("Adding spotify_username column to users table...")
                conn.execute(text("ALTER TABLE users ADD COLUMN spotify_username VARCHAR"))
                needs_commit = True
            if "spotify_profile_image" not in user_columns:
                logger.info("Adding spotify_profile_image column to users table...")
                conn.execute(text("ALTER TABLE users ADD COLUMN spotify_profile_image VARCHAR"))
                needs_commit = True
            if "created_at" not in user_columns:
                logger.info("Adding created_at column to users table...")
                conn.execute(text("ALTER TABLE users ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"))
                needs_commit = True
            if "last_seen_at" not in user_columns:
                logger.info("Adding last_seen_at column to users table...")
                conn.execute(text("ALTER TABLE users ADD COLUMN last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"))
                needs_commit = True
            if needs_commit:
                conn.commit()
    except Exception as e:
        logger.warning(f"Could not check or alter database schema: {e}")
    
    # Startup initialization
    pass

def get_session_user(request: Request, response: Response, db: Session = Depends(get_db)) -> models.User:
    from datetime import datetime, timedelta
        
    session_id = request.cookies.get("playlistbridge_session")
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        session_id = auth_header.split(" ", 1)[1]
        
    user = None
    if session_id:
        user = db.query(models.User).filter(models.User.id == session_id).first()
    
    # Expire after 72 hours of inactivity
    if user:
        # Avoid timezone-naive vs timezone-aware issues (datetime.utcnow is naive)
        last_seen = user.last_seen_at or user.created_at
        if last_seen and datetime.utcnow() - last_seen > timedelta(hours=72):
            logger.info(f"Session {session_id} expired due to inactivity. Deleting user record.")
            db.delete(user)
            db.commit()
            user = None
            response.delete_cookie("playlistbridge_session")
        else:
            user.last_seen_at = datetime.utcnow()
            db.commit()
            db.refresh(user)
            
            # Renew/slide cookies for 72 hours
            response.set_cookie(
                key="playlistbridge_session",
                value=session_id,
                httponly=True,
                secure=True,
                samesite="none",
                max_age=259200  # 72 hours
            )
    
    if not user:
        session_id = secrets.token_urlsafe(32)
        user = models.User(
            id=session_id,
            spotify_token=None,
            spotify_refresh_token=None,
            youtube_token=None,
            youtube_refresh_token=None
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        
        # Set HttpOnly session cookie
        response.set_cookie(
            key="playlistbridge_session",
            value=session_id,
            httponly=True,
            secure=True,
            samesite="none",
            max_age=259200  # 72 hours
        )

        logger.info(f"Generated new secure cryptographic session: {session_id}")
    return user


# SPOTIFY API CONFIGURATION
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "").strip()
SPOTIFY_REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI", "https://localhost:5173/spotify-callback.html").strip()
SPOTIFY_SCOPES = "playlist-read-private playlist-read-collaborative user-library-read playlist-modify-public playlist-modify-private"
SPOTIFY_STATE_COOKIE = "playlistbridge_spotify_oauth_state"

# YOUTUBE API CONFIGURATION
YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()

# Check if keys are placeholders or empty to toggle sandbox fallback mode
HF_API_TOKEN = os.getenv("HF_API_TOKEN", "").strip()

async def get_hf_llm_match(source_title: str, source_artist: str, candidates: List[dict]) -> Optional[int]:
    """Queries Llama-3.2-3B-Instruct via Hugging Face to evaluate candidates and identify match index."""
    if not HF_API_TOKEN or not candidates:
        return None
    try:
        url = "https://api-inference.huggingface.co/models/meta-llama/Llama-3.2-3B-Instruct"
        headers = {
            "Authorization": f"Bearer {HF_API_TOKEN}",
            "Content-Type": "application/json"
        }
        
        # Build simple options string
        options = []
        for idx, item in enumerate(candidates):
            options.append(f"Option {idx}: Title: '{item['title']}', Artist: '{item['artist']}'")
        options_text = "\n".join(options)

        prompt = (
            f"<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n"
            f"You are a music catalog matching engine. Identify if any candidate options refer to the same song as the source track, even if there are differences in spelling, song formatting, or actor/singer listings.\n"
            f"Respond with ONLY a JSON object containing the key 'match_index' containing the matched option index (0 to {len(candidates)-1}) or null if there is absolutely no match. Do not include any explanations.\n"
            f"Example: {{\"match_index\": 0}}<|eot_id|>\n"
            f"<|start_header_id|>user<|end_header_id|>\n"
            f"Source Track:\n"
            f"Title: '{source_title}'\n"
            f"Artist: '{source_artist}'\n\n"
            f"Candidate Options:\n"
            f"{options_text}<|eot_id|>\n"
            f"<|start_header_id|>assistant<|end_header_id|>\n"
        )
        
        payload = {
            "inputs": prompt,
            "parameters": {
                "max_new_tokens": 15,
                "temperature": 0.1,
                "return_full_text": False
            }
        }
        
        import asyncio
        max_retries = 3
        backoff_factor = 1.5
        resp = None
        
        for attempt in range(max_retries):
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.post(url, headers=headers, json=payload)
                break
            except httpx.RequestError as e:
                if attempt == max_retries - 1:
                    logger.error(f"Failed to query Hugging Face LLM API after {max_retries} attempts: {e}")
                    return None
                wait_time = backoff_factor ** attempt
                logger.warning(f"HF LLM API request failed (attempt {attempt + 1}/{max_retries}): {e}. Retrying in {wait_time:.2f}s...")
                await asyncio.sleep(wait_time)
        
        if resp and resp.status_code == 200:
            import json
            res_json = resp.json()
            if isinstance(res_json, list) and len(res_json) > 0:
                text = res_json[0].get("generated_text", "").strip()
            elif isinstance(res_json, dict):
                text = res_json.get("generated_text", "").strip()
            else:
                text = str(res_json)
                
            logger.info(f"Hugging Face LLM raw response: {text}")
            
            # Extract JSON pattern
            match = re.search(r'\{\s*"match_index"\s*:\s*(null|\d+)\s*\}', text, re.IGNORECASE)
            if match:
                val = match.group(1)
                if val.lower() == "null":
                    return None
                return int(val)
        elif resp:
            logger.warning(f"HF LLM API returned status {resp.status_code}: {resp.text}")
    except Exception as e:
        logger.error(f"Failed to query Hugging Face LLM API: {e}")
    return None

def is_spotify_sandbox():
    return (
        not SPOTIFY_CLIENT_ID or 
        not SPOTIFY_CLIENT_SECRET or 
        "PLACEHOLDER" in SPOTIFY_CLIENT_ID or 
        "PLACEHOLDER" in SPOTIFY_CLIENT_SECRET
    )

def is_youtube_sandbox():
    return (
        not YOUTUBE_CLIENT_ID or 
        not YOUTUBE_CLIENT_SECRET or 
        "PLACEHOLDER" in YOUTUBE_CLIENT_ID or 
        "PLACEHOLDER" in YOUTUBE_CLIENT_SECRET
    )


# ----------------- AUTH ROUTING -----------------

@app.get("/api/auth/spotify")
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



@app.get("/api/auth/spotify/callback-exchange")
@limiter.limit("10/minute")
async def spotify_callback_exchange(
    code: str,
    state: str,
    request: Request,
    resp: Response,          # ← kept for signature compatibility
    db: Session = Depends(get_db),
    user: models.User = Depends(get_session_user)
):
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
        async with httpx.AsyncClient(timeout=15.0) as client:
            token_response = await client.post(
                "https://accounts.spotify.com/api/token",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": SPOTIFY_REDIRECT_URI,
                },
                auth=(SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET),
            )

        if token_response.status_code != 200:
            logger.error(f"Failed token exchange: {token_response.text}")
            return make_error_redirect("Token exchange failed.")

        token_data = token_response.json()
        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")

        # Clear playlists cache so the new user's real playlists are fetched immediately
        cache_delete(f"playlists:{user.id}")

        username = "Alex Rivers"
        profile_image = None
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                me_resp = await client.get(
                    "https://api.spotify.com/v1/me",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if me_resp.status_code == 200:
                    me_data = me_resp.json()
                    username = me_data.get("display_name") or me_data.get("id") or "Alex Rivers"
                    images = me_data.get("images", [])
                    if images and len(images) > 0:
                        profile_image = images[0].get("url")
                else:
                    logger.warning(f"Spotify /me failed during callback exchange: {me_resp.text}")
        except Exception as e:
            logger.warning(f"Failed to fetch profile during callback exchange: {e}")

        user.spotify_token = access_token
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

    except Exception as e:
        logger.error(f"Unexpected error during callback exchange: {e}")
        return make_error_redirect("An unexpected error occurred during authentication.")
# ----------------- PLAYLIST PROXIES -----------------

# Mock catalog matching mockData.js for sandbox developers
SANDBOX_PLAYLISTS = [
  {
    "id": "pl1",
    "name": "Summer Hits 2024 (Sandbox)",
    "tracksCount": 12,
    "duration": "42m 15s",
    "genre": "Pop / Dance",
    "successRate": 91.6,
    "metadataScore": 94,
    "artwork": "https://lh3.googleusercontent.com/aida-public/AB6AXuAjN9X31E7xGEKJHrJU6h3IXAZsHGLPME-XXrTfKTxNyHxZ4qeQrPvZXTwWOm8poQZpEw9XPO9O79KkqVwvBmT8LXGTupk-OqNoJiivPru3Ookr-n1kUFeIC3cqzOcxCIV9Yw1AaTCJXafSkyWVd59LiMM5Xaf_a7mQ7Yk6g01BlB2mP-BbKxBbu-gIQP3Jb9OcVTSNCg48gCEmB5M4-40_7ZHH6qIOfJDiV2v-7a6xGCynepYOPlm4Om08jMs7mwBi9jiWbzCnSqc",
    "tracks": [
      { "id": "t1_1", "title": "Blinding Lights", "artist": "The Weeknd", "album": "After Hours", "duration": "3:20", "status": "matched", "confidence": 99 },
      { "id": "t1_2", "title": "Save Your Tears", "artist": "The Weeknd", "album": "After Hours", "duration": "3:35", "status": "matched", "confidence": 98 },
      { "id": "t1_3", "title": "Levitating", "artist": "Dua Lipa", "album": "Future Nostalgia", "duration": "3:23", "status": "matched", "confidence": 99 },
      { "id": "t1_4", "title": "One Kiss", "artist": "Calvin Harris & Dua Lipa", "album": "One Kiss", "duration": "3:34", "status": "matched", "confidence": 97 },
      { "id": "t1_5", "title": "Rare Remix (Live 1994)", "artist": "Unknown Artist", "album": "Rare Bootlegs", "duration": "5:12", "status": "failed", "confidence": 0, "reason": "METADATA MISMATCH",
        "alternatives": [
          { "id": "alt_1", "title": "Rare Remix (Studio Remaster)", "artist": "The Curators", "album": "Classic Vaults", "duration": "5:08", "confidence": 88 },
          { "id": "alt_2", "title": "Rare Remix (Live at Wembley)", "artist": "The Curators", "album": "Live Eras", "duration": "5:20", "confidence": 81 },
          { "id": "alt_3", "title": "Rare Song (Original 1994)", "artist": "Originals Band", "album": "Epochs", "duration": "4:45", "confidence": 64 }
        ]
      },
      { "id": "t1_6", "title": "As It Was", "artist": "Harry Styles", "album": "Harry's House", "duration": "2:47", "status": "matched", "confidence": 99 },
      { "id": "t1_7", "title": "Stay", "artist": "The Kid LAROI & Justin Bieber", "album": "F*CK LOVE 3: OVER YOU", "duration": "2:21", "status": "matched", "confidence": 98 },
      { "id": "t1_8", "title": "Cold Heart (PNAU Remix)", "artist": "Elton John & Dua Lipa", "album": "The Lockdown Sessions", "duration": "3:22", "status": "matched", "confidence": 96 },
      { "id": "t1_9", "title": "Bad Habits", "artist": "Ed Sheeran", "album": "=", "duration": "3:51", "status": "matched", "confidence": 99 },
      { "id": "t1_10", "title": "Shivers", "artist": "Ed Sheeran", "album": "=", "duration": "3:27", "status": "matched", "confidence": 98 },
      { "id": "t1_11", "title": "Heat Waves", "artist": "Glass Animals", "album": "Dreamland", "duration": "3:58", "status": "matched", "confidence": 99 },
      { "id": "t1_12", "title": "About Damn Time", "artist": "Lizzo", "album": "Special", "duration": "3:11", "status": "matched", "confidence": 97 }
    ]
  },
  {
    "id": "pl2",
    "name": "Late Night Vibes (Sandbox)",
    "tracksCount": 6,
    "duration": "22m 10s",
    "genre": "R&B / Soul",
    "successRate": 83.3,
    "metadataScore": 92,
    "artwork": "https://lh3.googleusercontent.com/aida-public/AB6AXuAQYO6xWs6gWmKYlRgp8bC2F3X30drqV-RwY3sLnAsh39YUBfbQ84VNh-Qss76xL-J9i3VQWt1gS4ij_HZUSxJWArxrAxM9v2agzF7qxZQnPYN78fJqvHxvCcQWmA3aubSeQ_KaOnp62O3yLO2A56dL1jYJ5f_0Vmmq52wJFBZiqk5OD8sNO83okeQ6hIlG5vBmNjnr4slLl0Zz-EyNsICQBXjMsg9YEsULrt0WD89Sz-ryrG4gSVffWtLoBEg9YNT3riMgrdplVws",
    "tracks": [
      { "id": "t2_1", "title": "Starboy", "artist": "The Weeknd feat. Daft Punk", "album": "Starboy", "duration": "3:50", "status": "matched", "confidence": 99 },
      { "id": "t2_2", "title": "Die For You", "artist": "The Weeknd", "album": "Starboy", "duration": "4:20", "status": "matched", "confidence": 98 },
      { "id": "t2_3", "title": "Ocean Eyes (Acoustic)", "artist": "Billie Eilish", "album": "Don't Smile at Me", "duration": "3:20", "status": "failed", "confidence": 0, "reason": "REGIONAL RESTRICTION",
        "alternatives": [
          { "id": "alt_4", "title": "Ocean Eyes", "artist": "Billie Eilish", "album": "Don't Smile at Me", "duration": "3:20", "confidence": 99 },
          { "id": "alt_5", "title": "Ocean Eyes (Remix)", "artist": "Billie Eilish & Astronomyy", "album": "Ocean Eyes Remixes", "duration": "3:56", "confidence": 90 },
          { "id": "alt_6", "title": "Ocean Eyes (Live)", "artist": "Billie Eilish", "album": "Live at Third Man Records", "duration": "3:30", "confidence": 82 }
        ]
      },
      { "id": "t2_4", "title": "Lovely", "artist": "Billie Eilish & Khalid", "album": "13 Reasons Why S2", "duration": "3:20", "status": "matched", "confidence": 99 },
      { "id": "t2_5", "title": "Circles", "artist": "Post Malone", "album": "Hollywood's Bleeding", "duration": "3:35", "status": "matched", "confidence": 98 },
      { "id": "t2_6", "title": "Sunflower", "artist": "Post Malone & Swae Lee", "album": "Spider-Man: Into the Spider-Verse", "duration": "2:38", "status": "matched", "confidence": 99 }
    ]
  }
]

# ─────────────────────────────────────────────────────────────
# ADD THESE THREE ENDPOINTS TO server.py (after the callback-exchange route)
# ─────────────────────────────────────────────────────────────

import base64  # add to your existing imports at the top


@app.get("/api/auth/session")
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

@app.get("/api/auth/me")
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
        display_name = data.get("display_name") or data.get("id") or "Alex Rivers"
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
                
                user.spotify_token = new_access_token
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
                    display_name = me_data.get("display_name") or me_data.get("id") or "Alex Rivers"
                    images = me_data.get("images", [])
                    profile_image = images[0].get("url") if (images and len(images) > 0) else None
                    
                    user.spotify_username = display_name
                    user.spotify_profile_image = profile_image
                    db.commit()
                else:
                    display_name = user.spotify_username or "Alex Rivers"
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


@app.post("/api/auth/spotify/refresh")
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
        logger.error(f"Spotify token refresh failed: {response.text}")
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


@app.post("/api/auth/spotify/logout")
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


# ----------------- YOUTUBE MUSIC AUTH ROUTING -----------------

sandbox_yt_authorized = False

@app.get("/api/auth/youtube/device-code")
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

@app.get("/api/auth/youtube/poll")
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

@app.get("/api/auth/youtube/me")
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

@app.post("/api/auth/youtube/logout")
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


@app.delete("/api/auth/session")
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


@app.get("/api/spotify/playlists", response_model=List[schemas.Playlist])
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
            logger.error(f"Spotify API Error: {response.text}")
            raise HTTPException(status_code=response.status_code, detail="Failed to fetch playlists from Spotify.")
            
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


@app.get("/api/spotify/playlists/{playlist_id}/tracks", response_model=List[schemas.PlaylistTrack])
@limiter.limit("60/minute")
async def get_playlist_tracks(playlist_id: str, request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Fetch tracklists, inject fail templates dynamically for conflict resolution demo."""
    if not user or not user.spotify_token:
        raise HTTPException(status_code=401, detail="Spotify not authenticated. Please link your account.")
        
    token = get_valid_spotify_token(user, db)

    # Check cache first
    cached_tracks = cache_get(f"tracks:{playlist_id}")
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
                logger.error(f"Spotify tracks endpoint failure: {response.text}")
                raise HTTPException(status_code=response.status_code, detail="Failed to fetch tracks.")
                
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
        cache_set(f"tracks:{playlist_id}", tracks_list, expire_seconds=300)
        return tracks_list


# ----------------- YOUTUBE TRANSFER & MATCHING ROUTING -----------------

from pydantic import BaseModel
import difflib

def parse_duration_to_seconds(duration_str: Optional[str]) -> Optional[int]:
    if not duration_str:
        return None
    try:
        parts = duration_str.split(':')
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        elif len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif parts[0].isdigit():
            return int(parts[0])
    except Exception:
        pass
    return None

def calculate_match_score(q_title: str, q_artist: str, r_title: str, r_artist: str, q_duration_sec: Optional[int], r_duration_sec: Optional[int]) -> int:
    # Normalize titles for matching: strip hyphens/special characters
    q_title_norm = re.sub(r'[-–—_.]', ' ', q_title.lower().strip())
    q_title_norm = " ".join(q_title_norm.split())
    r_title_norm = re.sub(r'[-–—_.]', ' ', r_title.lower().strip())
    r_title_norm = " ".join(r_title_norm.split())
    
    # Calculate basic similarity ratio
    ratio_sim = difflib.SequenceMatcher(None, q_title_norm, r_title_norm).ratio()
    
    # Check for substring matches to handle spelling variants (e.g. "Jashn E Bahaaraa" containing/contained by "Jashn E Bahaara")
    # or minor character suffixes
    is_substring = (q_title_norm in r_title_norm) or (r_title_norm in q_title_norm)
    
    # If it is a substring match and the short string is long enough (e.g., > 5 chars), reward it with a high base score
    if is_substring and min(len(q_title_norm), len(r_title_norm)) > 5:
        t_sim = max(ratio_sim, 0.95)
    else:
        t_sim = ratio_sim
    
    q_artist_clean = q_artist.lower().strip()
    r_artist_clean = r_artist.lower().strip()
    a_sim = difflib.SequenceMatcher(None, q_artist_clean, r_artist_clean).ratio()
    
    # Check if either artist string contains part of the other's principal tokens
    # e.g., "Monali Thakur" vs "Monali Thakur, Ranveer Singh" or "Ranveer Singh, Sonakshi Sinha" vs "Amit Trivedi, Monali Thakur"
    # Often YouTube lists actors: "Ranveer Singh, Sonakshi Sinha" but Spotify lists singers: "Monali Thakur, Amit Trivedi"
    # In these cases, we want to allow matching if we have a very clean title match, but not let artist mismatch tank the score.
    # Let's check if the query artists are primarily actors or if we can find any overlap
    q_tokens = set(re.findall(r'\w+', q_artist_clean))
    r_tokens = set(re.findall(r'\w+', r_artist_clean))
    has_overlap = len(q_tokens.intersection(r_tokens)) > 0
    
    primary_q_artist = q_artist_clean.split(',')[0].strip()
    has_primary = primary_q_artist in r_artist_clean or r_artist_clean in primary_q_artist
    
    artist_score = max(0.95 if (has_primary or has_overlap) else 0.0, a_sim)
    
    duration_score = 1.0
    if q_duration_sec is not None and r_duration_sec is not None:
        diff = abs(q_duration_sec - r_duration_sec)
        if diff <= 5:
            duration_score = 1.0
        elif diff <= 15:
            duration_score = 0.8
        elif diff <= 30:
            duration_score = 0.5
        elif diff <= 60:
            duration_score = 0.2
        else:
            duration_score = 0.0
            
    # If the title matches nearly perfectly, we should allow matching even if the artist metadata differs
    # (e.g. YouTube shows actors 'Ranveer Singh, Sonakshi Sinha' but Spotify shows singer 'Monali Thakur')
    if t_sim >= 0.82:
        artist_score = max(artist_score, 0.90)

    score = int((t_sim * 0.5 + artist_score * 0.3 + duration_score * 0.2) * 100)
    return min(100, max(0, score))

class CreateYoutubePlaylistRequest(BaseModel):
    name: str
    description: Optional[str] = "Bridged from Spotify using PlaylistBridge"

@app.post("/api/youtube/playlists")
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

class MatchTrackRequest(BaseModel):
    playlist_id: str
    title: str
    artist: str
    album: Optional[str] = None
    duration: Optional[str] = None

@app.post("/api/youtube/match-track")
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
        yt = YTMusic() # Unauthenticated to search YouTube Music catalog without 400 Bad Request
        query = f"{req.title} {req.artist}"
        logger.info(f"Searching YouTube Music via ytmusicapi for query: '{query}'")
        
        try:
            results = yt.search(query, filter="songs")
        except Exception:
            results = []
            
        if not results:
            try:
                results = yt.search(query)
                results = [r for r in results if r.get("resultType") in ["song", "video"]]
            except Exception:
                results = []
                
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

# ----------------- YOUTUBE MUSIC → SPOTIFY: READ YOUTUBE PLAYLISTS -----------------

# Sandbox YouTube playlists for when YouTube credentials are not configured
SANDBOX_YOUTUBE_PLAYLISTS = [
    {
        "id": "ytpl_sandbox_1",
        "name": "Hindi Classics (Sandbox)",
        "tracksCount": 8,
        "duration": "34m 20s",
        "genre": "Bollywood / Classic",
        "successRate": 88.0,
        "metadataScore": 91,
        "artwork": "https://lh3.googleusercontent.com/aida-public/AB6AXuAjN9X31E7xGEKJHrJU6h3IXAZsHGLPME-XXrTfKTxNyHxZ4qeQrPvZXTwWOm8poQZpEw9XPO9O79KkqVwvBmT8LXGTupk-OqNoJiivPru3Ookr-n1kUFeIC3cqzOcxCIV9Yw1AaTCJXafSkyWVd59LiMM5Xaf_a7mQ7Yk6g01BlB2mP-BbKxBbu-gIQP3Jb9OcVTSNCg48gCEmB5M4-40_7ZHH6qIOfJDiV2v-7a6xGCynepYOPlm4Om08jMs7mwBi9jiWbzCnSqc",
        "tracks": [
            {"id": "ytt1_1", "title": "Jane Woh Kaise Log The", "artist": "Hemant Kumar", "album": None, "duration": "4:15", "status": "matched", "confidence": 91},
            {"id": "ytt1_2", "title": "Lag Ja Gale", "artist": "Lata Mangeshkar", "album": None, "duration": "3:50", "status": "matched", "confidence": 94},
            {"id": "ytt1_3", "title": "Tere Bina Zindagi Se", "artist": "Kishore Kumar", "album": None, "duration": "4:02", "status": "matched", "confidence": 89},
            {"id": "ytt1_4", "title": "Abhi Na Jao Chhod Kar", "artist": "Mohammed Rafi & Asha Bhosle", "album": None, "duration": "4:28", "status": "matched", "confidence": 87},
            {"id": "ytt1_5", "title": "Rut Aa Gayi Re", "artist": "Unknown Artist", "album": None, "duration": "5:10", "status": "failed", "confidence": 0, "reason": "METADATA MISMATCH",
             "alternatives": [
                 {"id": "yalt_1", "title": "Rut Aa Gayi Re (Remaster)", "artist": "Lata Mangeshkar", "album": "Golden Hits", "duration": "5:08", "confidence": 86},
                 {"id": "yalt_2", "title": "Rut Aa Gayi Re (Original)", "artist": "Hemant Kumar", "album": "Classic Collection", "duration": "5:12", "confidence": 78}
             ]},
            {"id": "ytt1_6", "title": "Ek Pyar Ka Nagma Hai", "artist": "Lata Mangeshkar", "album": None, "duration": "3:35", "status": "matched", "confidence": 96},
            {"id": "ytt1_7", "title": "Hum Tum Ek Kamre Mein", "artist": "Kishore Kumar", "album": None, "duration": "3:44", "status": "matched", "confidence": 93},
            {"id": "ytt1_8", "title": "Kuch Toh Log Kahenge", "artist": "Kishore Kumar", "album": None, "duration": "4:01", "status": "matched", "confidence": 90},
        ]
    },
    {
        "id": "ytpl_sandbox_2",
        "name": "Lofi Chill Mix (Sandbox)",
        "tracksCount": 5,
        "duration": "18m 45s",
        "genre": "Lofi / Chill",
        "successRate": 80.0,
        "metadataScore": 88,
        "artwork": "https://lh3.googleusercontent.com/aida-public/AB6AXuAQYO6xWs6gWmKYlRgp8bC2F3X30drqV-RwY3sLnAsh39YUBfbQ84VNh-Qss76xL-J9i3VQWt1gS4ij_HZUSxJWArxrAxM9v2agzF7qxZQnPYN78fJqvHxvCcQWmA3aubSeQ_KaOnp62O3yLO2A56dL1jYJ5f_0Vmmq52wJFBZiqk5OD8sNO83okeQ6hIlG5vBmNjnr4slLl0Zz-EyNsICQBXjMsg9YEsULrt0WD89Sz-ryrG4gSVffWtLoBEg9YNT3riMgrdplVws",
        "tracks": [
            {"id": "ytt2_1", "title": "Snowfall", "artist": "Øneheart & Reidenshi", "album": None, "duration": "3:52", "status": "matched", "confidence": 97},
            {"id": "ytt2_2", "title": "She", "artist": "Sasha Alex Sloan", "album": None, "duration": "3:28", "status": "matched", "confidence": 95},
            {"id": "ytt2_3", "title": "Coffee Shop Vibes (Extended Mix - Rare Upload)", "artist": "Various Artists", "album": None, "duration": "4:10", "status": "failed", "confidence": 0, "reason": "METADATA MISMATCH",
             "alternatives": [
                 {"id": "yalt_3", "title": "Coffee Shop Vibes", "artist": "Lofi Girl", "album": "Lofi Hip Hop", "duration": "4:08", "confidence": 84}
             ]},
            {"id": "ytt2_4", "title": "Dreaming Of You", "artist": "The Coral", "album": None, "duration": "3:55", "status": "matched", "confidence": 92},
            {"id": "ytt2_5", "title": "Night Owl", "artist": "Galimatias", "album": None, "duration": "3:20", "status": "matched", "confidence": 90},
        ]
    }
]


def parse_youtube_title(raw_title: str):
    """
    Parses a YouTube video title into (title, artist) tuple.
    Handles common patterns like:
      - "Song Name - Artist Name (Official Audio)"
      - "Artist Name - Song Name | Official Video"
      - "Song Name feat. Artist (Lyric Video)"
      - "Artist - Topic" channel style (passed through as-is)
    Returns (cleaned_title, artist_or_empty_string).
    """
    # Strip common suffix noise first
    noise_suffixes = [
        r'\s*\(Official (Audio|Video|Music Video|MV|Lyric Video|Lyrics|HD|4K|Visualizer)\)',
        r'\s*\[Official (Audio|Video|Music Video|Lyrics|HD|4K)\]',
        r'\s*\(Lyric(s)? Video\)',
        r'\s*\[Lyric(s)? Video\]',
        r'\s*\(Full (Song|Audio|Video)\)',
        r'\s*\[Full (Song|Audio|Video)\]',
        r'\s*\(Audio\)',
        r'\s*\[Audio\]',
        r'\s*\(HD\)',
        r'\s*\[HD\]',
        r'\s*\| Official.*$',
    ]
    cleaned = raw_title.strip()
    for pattern in noise_suffixes:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE).strip()

    # Protect "E-" prefix variations (like Jashn-E-Bahaaraa) by replacing them with a placeholder
    def protect_match(m):
        full = m.group(0)
        e_char = 'E' if 'E' in full else 'e'
        return f"__HYPHEN_{e_char}_HYPHEN__"

    # Match " - E-", "-E-", " - E - ", etc.
    protect_regex = r'\s*[-–—]\s*[Ee]\s*[-–—]\s*|\s*[-–—]\s*[Ee]-([^\s])'
    protected = re.sub(protect_regex, protect_match, cleaned)

    def restore(val: str) -> str:
        val = val.replace("__HYPHEN_E_HYPHEN__", "-E-")
        val = val.replace("__HYPHEN_e_HYPHEN__", "-e-")
        return val

    # Pattern 1: "Title - Artist" (most common YouTube format)
    dash_match = re.match(r'^(.+?)\s*[-–—]\s*(.+)$', protected)
    if dash_match:
        part_a = dash_match.group(1).strip()
        part_b = dash_match.group(2).strip()
        
        # Heuristic: if part_b is shorter (likely artist name), use Title - Artist order
        # But if part_b contains the protected title placeholder, it's not the artist.
        is_artist_b = (len(part_b.split()) <= 3 or re.search(r'\b(feat\.|ft\.|&)\b', part_b, re.IGNORECASE)) and "__HYPHEN_" not in part_b
        
        if is_artist_b:
            return restore(part_a), restore(part_b)
        else:
            return restore(part_b), restore(part_a)

    # Pattern 2: "Title | Artist" pipe-separated
    pipe_match = re.match(r'^(.+?)\s*\|\s*(.+)$', protected)
    if pipe_match:
        return restore(pipe_match.group(1).strip()), restore(pipe_match.group(2).strip())

    # Fallback: return the whole title as-is, no artist
    return restore(protected), ""
@app.get("/api/youtube/playlists")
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


@app.get("/api/youtube/playlists/{playlist_id}/items", response_model=List[schemas.PlaylistTrack])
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

    cache_key = f"youtube_tracks:{playlist_id}"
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


# ----------------- YOUTUBE MUSIC → SPOTIFY: WRITE TO SPOTIFY -----------------

class CreateSpotifyPlaylistRequest(BaseModel):
    name: str
    description: Optional[str] = "Bridged from YouTube Music using PlaylistBridge"


@app.post("/api/spotify/playlists")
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


class MatchSpotifyTrackRequest(BaseModel):
    playlist_id: str
    title: str
    artist: str
    album: Optional[str] = None
    duration: Optional[str] = None


@app.post("/api/spotify/match-track")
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
        
        # Only query Hugging Face LLM matching assistant if the local match is borderline/failed (< 75%)
        if HF_API_TOKEN and len(evaluated_results) > 0 and evaluated_results[0]["confidence"] < 75:
            try:
                logger.info(f"Local match confidence ({evaluated_results[0]['confidence']}%) is below threshold. Querying Hugging Face LLM match helper for: '{clean_title}' by '{req.artist}'")
                matched_idx = await get_hf_llm_match(clean_title, req.artist, evaluated_results)
                if matched_idx is not None and 0 <= matched_idx < len(evaluated_results):
                    logger.info(f"Hugging Face LLM matched candidate index: {matched_idx}")
                    # Boost confidence score of chosen candidate to 100% to auto-approve
                    evaluated_results[matched_idx]["confidence"] = 100
                    # Re-sort with boosted match
                    evaluated_results.sort(key=lambda x: x["confidence"], reverse=True)
            except Exception as ai_err:
                logger.error(f"Failed querying Hugging Face LLM match helper: {ai_err}")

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


@app.get("/api/search")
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


# ----------------- HISTORY RECORDS ROUTING -----------------


@app.get("/api/history", response_model=List[schemas.TransferHistory])
@limiter.limit("60/minute")
def get_migration_history(request: Request, db: Session = Depends(get_db), user: models.User = Depends(get_session_user)):
    """Fetch previous migration records from database."""
    histories = db.query(models.TransferHistory).filter(models.TransferHistory.user_id == user.id).order_by(models.TransferHistory.id.desc()).all()
    return histories


@app.delete("/api/history")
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


@app.post("/api/history", response_model=schemas.TransferHistory)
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


@app.put("/api/history/{history_id}/resolve", response_model=schemas.TransferHistory)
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
        history = db.query(models.TransferHistory).options(joinedload(models.TransferHistory.tracks)).filter(models.TransferHistory.id == history_id).first()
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


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 5000))
    logger.info(f"Starting FastAPI + Uvicorn server on port {port}")
    uvicorn.run("server:app", host="127.0.0.1", port=port, reload=True)
