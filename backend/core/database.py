import os
import base64
import logging
from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session
from cryptography.fernet import Fernet
from sqlalchemy import String, TypeDecorator
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Load environment variables
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

# Auto-fallback to local SQLite if DATABASE_URL is not configured
if not DATABASE_URL:
    DATABASE_URL = "sqlite:///./playlistbridge.db"
else:
    # Pin every Postgres scheme to psycopg2, the driver in requirements.txt. SQLAlchemy 2.1 made
    # psycopg 3 the default for plain postgresql://, which is not installed and crashed boot.
    import re
    DATABASE_URL = re.sub(r"^postgres(?:ql)?(?:\+\w+)?://", "postgresql+psycopg2://", DATABASE_URL)

    # URL-encode the password part if it contains special characters like '@'
    if DATABASE_URL.startswith("postgresql+psycopg2://"):
        from urllib.parse import quote_plus, unquote
        try:
            prefix = "postgresql+psycopg2://"
            rest = DATABASE_URL[len(prefix):]
            if "@" in rest:
                # The last '@' separates credentials from host/port/database
                creds, host_part = rest.rsplit("@", 1)
                if ":" in creds:
                    username, password = creds.split(":", 1)
                    # unquote first so an already-encoded password (as Supabase gives it) is not double-encoded
                    encoded_password = quote_plus(unquote(password))
                    DATABASE_URL = f"{prefix}{username}:{encoded_password}@{host_part}"
        except Exception:
            pass

    if ".supabase.co" in DATABASE_URL and "pooler.supabase.com" not in DATABASE_URL:
        # Supabase direct hosts are IPv6-only; Render has no outbound IPv6, so connections fail with "Network is unreachable".
        logging.getLogger("server").error("DATABASE_URL uses Supabase's direct host. On Render use the Supavisor pooler URL (*.pooler.supabase.com) instead.")

# SQLite requirements (disable thread check for multiple fast queries)
connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    # Render free instances sleep and Supabase drops idle connections: check before use, recycle stale ones.
    **({} if DATABASE_URL.startswith("sqlite") else {"pool_pre_ping": True, "pool_recycle": 300}),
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



logger = logging.getLogger("server")

# Load or generate encryption key
ENCRYPTION_KEY = os.getenv("FERNET_KEY") or os.getenv("ENCRYPTION_KEY")
if not ENCRYPTION_KEY and os.getenv("RENDER"):
    # Render's disk is ephemeral: a generated key would change on every restart and make every stored token unreadable.
    raise RuntimeError("FERNET_KEY is not set. Generate one with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\" and add it in Render > Environment.")
if not ENCRYPTION_KEY:
    key_file = os.path.join(os.path.dirname(__file__), ".encryption_key")
    if os.path.exists(key_file):
        try:
            with open(key_file, "r") as f:
                ENCRYPTION_KEY = f.read().strip()
        except Exception as e:
            logger.warning(f"Could not read local encryption key file: {e}")
    
    if not ENCRYPTION_KEY:
        try:
            from cryptography.fernet import Fernet
            ENCRYPTION_KEY = Fernet.generate_key().decode()
            with open(key_file, "w") as f:
                f.write(ENCRYPTION_KEY)
            logger.info("Generated a new persistent local encryption key in backend/.encryption_key")
        except Exception as e:
            logger.warning(f"Could not generate/save local encryption key: {e}")
            ENCRYPTION_KEY = "fallback_encryption_key_needs_to_be_32_bytes_long="


try:
    fernet = Fernet(ENCRYPTION_KEY.encode())
except Exception as e:
    logger.error(f"Invalid encryption key: {e}")
    fernet = None

def encrypt_token(plain_text: str) -> str:
    if not plain_text or not fernet:
        return plain_text
    try:
        return fernet.encrypt(plain_text.encode()).decode()
    except Exception as e:
        logger.error(f"Failed to encrypt token: {e}")
        return plain_text

def decrypt_token(cipher_text: str) -> str:
    if not cipher_text or not fernet:
        return cipher_text
    try:
        if cipher_text.startswith("gAAAA"):
            return fernet.decrypt(cipher_text.encode()).decode()
    except Exception as e:
        logger.error(f"Failed to decrypt token: {e}")
    return cipher_text

class EncryptedString(TypeDecorator):
    """SQLAlchemy TypeDecorator that automatically encrypts values on write and decrypts on read."""
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return encrypt_token(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return decrypt_token(value)


def startup_db():

    logger.info("Initializing relational database tables...")

    Base.metadata.create_all(bind=engine)

    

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



