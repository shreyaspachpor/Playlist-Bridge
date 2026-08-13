import base64  # add to your existing imports at the top

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from core.config import *


def get_valid_spotify_token(db_user, db: Session) -> str:
    """Returns a valid Spotify access token for server-side use. Refreshes if expired."""
    import time
    if not db_user or not db_user.spotify_token:
        raise HTTPException(status_code=401, detail="Spotify not authenticated. Please link your account.")
    if db_user.spotify_token.startswith("mock_"):
        return db_user.spotify_token

    # Check if close to expiration (60 seconds buffer)
    if db_user.spotify_token_expires_at and time.time() < db_user.spotify_token_expires_at - 60 and db_user.spotify_token:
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
            db_user.spotify_token_expires_at = int(time.time()) + token_data.get("expires_in", 3600)
            if token_data.get("refresh_token"):
                db_user.spotify_refresh_token = token_data["refresh_token"]
            db.commit()
            logger.info("Server-side Spotify token refresh succeeded.")
            return new_token
        else:
            logger.warning(f"Server-side Spotify token refresh returned {resp.status_code}, using existing token.")
            return db_user.spotify_token
    except httpx.RequestError as e:
        logger.warning(f"Network error during Spotify token refresh: {e}")
        return db_user.spotify_token
    except Exception as e:
        import traceback
        logger.warning(f"Unexpected error during Spotify token refresh: {e}\n{traceback.format_exc()}")
        return db_user.spotify_token


async def exchange_spotify_auth_code(code: str) -> dict:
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
        logger.error(f"Failed token exchange: (status {token_response.status_code})")
        raise ValueError("Token exchange failed.")
    return token_response.json()


async def fetch_spotify_profile(access_token: str) -> dict:
    async with httpx.AsyncClient(timeout=15.0) as client:
        me_resp = await client.get(
            "https://api.spotify.com/v1/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if me_resp.status_code != 200:
        logger.warning(f"Spotify /me failed: {me_resp.text}")
        raise ValueError("Failed to fetch profile.")
    
    me_data = me_resp.json()
    username = me_data.get("display_name") or me_data.get("id")
    images = me_data.get("images", [])
    profile_image = images[0].get("url") if images and len(images) > 0 else None
    
    return {"username": username, "profile_image": profile_image}


