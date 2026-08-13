from datetime import datetime

from core.database import Base, EncryptedString
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, index=True)
    spotify_token = Column(EncryptedString, nullable=True)
    spotify_refresh_token = Column(EncryptedString, nullable=True)
    spotify_token_expires_at = Column(Integer, nullable=True)
    youtube_token = Column(EncryptedString, nullable=True)
    youtube_refresh_token = Column(EncryptedString, nullable=True)
    spotify_username = Column(String, nullable=True)
    spotify_profile_image = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class TransferHistory(Base):
    __tablename__ = "transfer_history"

    id = Column(String, primary_key=True, index=True)
    user_id = Column(String, nullable=True, index=True)
    playlist_id = Column(String, index=True)
    playlist_name = Column(String)
    playlist_artwork = Column(String, nullable=True)
    source = Column(String)
    destination = Column(String)
    total_tracks = Column(Integer)
    matched_tracks_count = Column(Integer)
    failed_tracks_count = Column(Integer)
    accuracy = Column(Integer)
    duration = Column(String)
    date = Column(String)
    status = Column(String)
    youtube_playlist_id = Column(String, nullable=True)
    spotify_playlist_id = Column(String, nullable=True)

    # Relationship to track logs
    tracks = relationship("TrackRecord", back_populates="history", cascade="all, delete-orphan")

class TrackRecord(Base):
    __tablename__ = "track_records"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    transfer_id = Column(String, ForeignKey("transfer_history.id"))
    title = Column(String)
    artist = Column(String)
    album = Column(String, nullable=True)
    duration = Column(String, nullable=True)
    status = Column(String)  # "matched" or "failed"
    confidence = Column(Integer, nullable=True)
    reason = Column(String, nullable=True)  # "METADATA MISMATCH", "CONTENT UNAVAILABLE", "REGIONAL RESTRICTION"

    # Parent relationship
    history = relationship("TransferHistory", back_populates="tracks")
