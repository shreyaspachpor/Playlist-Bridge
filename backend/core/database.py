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



logger = logging.getLogger("server")

# Load or generate encryption key
ENCRYPTION_KEY = os.getenv("FERNET_KEY") or os.getenv("ENCRYPTION_KEY")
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



