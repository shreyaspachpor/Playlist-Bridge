import base64  # add to your existing imports at the top

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from core.config import *


def sync_youtube_oauth_file(db_user):
    """Reconstruct oauth.json file from database credentials if needed (no-op in multi-user mode)."""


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
            logger.error(f"Failed to refresh YouTube token (status {resp.status_code})")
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


