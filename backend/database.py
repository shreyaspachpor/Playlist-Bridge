import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

# Auto-fallback to local SQLite if DATABASE_URL is not configured
if not DATABASE_URL:
    DATABASE_URL = "sqlite:///./playlistbridge.db"
else:
    # Standardize heroku/railway database schemes to postgresql://
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

    # URL-encode the password part if it contains special characters like '@'
    if DATABASE_URL.startswith("postgresql://"):
        from urllib.parse import quote_plus
        try:
            prefix = "postgresql://"
            rest = DATABASE_URL[len(prefix):]
            if "@" in rest:
                # The last '@' separates credentials from host/port/database
                creds, host_part = rest.rsplit("@", 1)
                if ":" in creds:
                    username, password = creds.split(":", 1)
                    # Encode password while leaving username intact
                    encoded_password = quote_plus(password)
                    DATABASE_URL = f"{prefix}{username}:{encoded_password}@{host_part}"
        except Exception:
            pass

# SQLite requirements (disable thread check for multiple fast queries)
connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# FastAPI database session dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
