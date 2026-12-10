import logging
import os

from dotenv import load_dotenv
from slowapi import Limiter
from slowapi.util import get_remote_address

load_dotenv()

logger = logging.getLogger("server")
limiter = Limiter(key_func=get_remote_address, enabled=False)
FRONTEND_URL = os.getenv("FRONTEND_URL", "https://127.0.0.1:5173").strip()
origins = [
    "https://127.0.0.1:5173",
    "https://localhost:5173",
    "http://localhost:5173",
    "https://localhost:3000",
    "https://playlist-bridge-three.vercel.app",
]
# FRONTEND_URL may hold several comma-separated origins (e.g. a Vercel preview URL)
ALLOWED_ORIGINS = list(dict.fromkeys(origins + [o.strip().rstrip("/") for o in FRONTEND_URL.split(",") if o.strip()]))
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "").strip()
SPOTIFY_REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI", "https://localhost:5173/spotify-callback.html").strip()
SPOTIFY_SCOPES = "playlist-read-private playlist-read-collaborative user-library-read playlist-modify-public playlist-modify-private"
SPOTIFY_STATE_COOKIE = "playlistbridge_spotify_oauth_state"
YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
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
sandbox_yt_authorized = False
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
