from typing import List, Optional

from pydantic import BaseModel


class TrackRecordBase(BaseModel):
    title: str
    artist: str
    album: Optional[str] = None
    duration: Optional[str] = None
    status: str
    confidence: Optional[int] = None
    reason: Optional[str] = None

class TrackRecordCreate(TrackRecordBase):
    pass

class TrackRecord(TrackRecordBase):
    id: int
    transfer_id: str

    class Config:
        from_attributes = True

class TransferHistoryBase(BaseModel):
    id: str
    user_id: Optional[str] = None
    playlist_id: str
    playlist_name: str
    playlist_artwork: Optional[str] = None
    source: str
    destination: str
    total_tracks: int
    matched_tracks_count: int
    failed_tracks_count: int
    accuracy: int
    duration: str
    date: str
    status: str
    youtube_playlist_id: Optional[str] = None
    spotify_playlist_id: Optional[str] = None

class TransferHistoryCreate(TransferHistoryBase):
    tracks: List[TrackRecordBase] = []

class TransferHistory(TransferHistoryBase):
    tracks: List[TrackRecord] = []

    class Config:
        from_attributes = True

class UserBase(BaseModel):
    id: str
    spotify_token: Optional[str] = None
    spotify_refresh_token: Optional[str] = None
    youtube_token: Optional[str] = None
    youtube_refresh_token: Optional[str] = None

class User(UserBase):
    class Config:
        from_attributes = True

class PlaylistTrack(BaseModel):
    id: str
    title: str
    artist: str
    album: Optional[str] = None
    duration: str
    status: str
    confidence: int
    reason: Optional[str] = None
    alternatives: Optional[List[dict]] = None

class Playlist(BaseModel):
    id: str
    name: str
    tracksCount: int
    duration: str
    genre: str
    successRate: float
    metadataScore: int
    artwork: Optional[str] = None
    tracks: List[PlaylistTrack] = []


class CreateYoutubePlaylistRequest(BaseModel):
    name: str
    description: Optional[str] = "Bridged from Spotify using PlaylistBridge"

class MatchTrackRequest(BaseModel):
    playlist_id: str
    title: str
    artist: str
    album: Optional[str] = None
    duration: Optional[str] = None

class CreateSpotifyPlaylistRequest(BaseModel):
    name: str
    description: Optional[str] = "Bridged from YouTube Music using PlaylistBridge"


class MatchSpotifyTrackRequest(BaseModel):
    playlist_id: str
    title: str
    artist: str
    album: Optional[str] = None
    duration: Optional[str] = None


