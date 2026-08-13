import base64  # add to your existing imports at the top
import secrets

from core.database import get_db
from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from models import models
from core.config import *
from models import models


def get_session_user(request: Request, response: Response, db: Session = Depends(get_db)) -> models.User:
    from datetime import datetime, timedelta
        
    session_id = request.cookies.get("playlistbridge_session")
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        session_id = auth_header.split(" ", 1)[1]
        
    csrf_token = request.cookies.get("playlistbridge_csrf")
    if request.method in ["POST", "PUT", "DELETE", "PATCH"]:
        if not auth_header:
            client_csrf = request.headers.get("X-CSRF-Token")
            if not csrf_token or not client_csrf or csrf_token != client_csrf:
                from fastapi import HTTPException
                raise HTTPException(status_code=403, detail="CSRF validation failed")
        
    user = None
    if session_id:
        user = db.query(models.User).filter(models.User.id == session_id).first()
    
    # Expire after 30 days of inactivity
    if user:
        # Avoid timezone-naive vs timezone-aware issues (datetime.utcnow is naive)
        last_seen = user.last_seen_at or user.created_at
        if last_seen and datetime.utcnow() - last_seen > timedelta(days=30):
            logger.info(f"Session {session_id} expired due to inactivity. Deleting user record.")
            db.delete(user)
            db.commit()
            user = None
            response.delete_cookie("playlistbridge_session")
        else:
            user.last_seen_at = datetime.utcnow()
            db.commit()
            db.refresh(user)
            
            # Renew/slide cookies for 30 days
            response.set_cookie(
                key="playlistbridge_session",
                value=session_id,
                httponly=True,
                secure=True,
                samesite="none",
                max_age=2592000  # 30 days
            )
            response.set_cookie(
                key="playlistbridge_csrf",
                value=session_id,
                httponly=False,
                secure=True,
                samesite="none",
                max_age=2592000  # 30 days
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
            max_age=2592000  # 30 days
        )
        response.set_cookie(
            key="playlistbridge_csrf",
            value=session_id,
            httponly=False,
            secure=True,
            samesite="none",
            max_age=2592000  # 30 days
        )

        logger.info(f"Generated new secure cryptographic session: {session_id}")
    return user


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


