import logging
import os

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

# Import API routers
from api import auth, playlists, transfers
# Import core infrastructure
from core.config import ALLOWED_ORIGINS, limiter
from core.database import startup_db

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(title="Playlist Bridge API")

# Rate limiting setup
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS Setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Application startup events
@app.on_event("startup")
def on_startup():
    startup_db()

@app.get("/api/health")
def health():
    return {"status": "ok"}

# Include routers
app.include_router(auth.router)
app.include_router(playlists.router)
app.include_router(transfers.router)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    logger.info(f"Starting modular FastAPI + Uvicorn server on port {port}")
    uvicorn.run("server:app", host="0.0.0.0", port=port)
