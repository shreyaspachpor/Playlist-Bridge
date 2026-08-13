import json
import logging
import os

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("cache_manager")

REDIS_URL = os.getenv("REDIS_URL")

class InMemoryCache:
    """Fall-back memory dictionary database mimicking basic Redis get/set behavior."""
    def __init__(self):
        self._store = {}
        logger.info("Initializing fallback In-Memory Cache.")

    def get(self, key):
        return self._store.get(key)

    def set(self, key, value, ex=None):
        # We store the raw string values
        self._store[key] = str(value)
        return True

    def delete(self, key):
        if key in self._store:
            del self._store[key]
            return True
        return False

    def flushall(self):
        self._store.clear()
        return True

# Initialize client connection
redis_client = None

if REDIS_URL:
    try:
        import redis
        redis_client = redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=2)
        # Verify connection
        redis_client.ping()
        logger.info("Connected to Redis server successfully.")
    except Exception as e:
        logger.warning(f"Failed to connect to Redis at {REDIS_URL}: {e}. Falling back to In-Memory Cache.")
        redis_client = InMemoryCache()
else:
    logger.info("REDIS_URL not configured. Using In-Memory Cache fallback.")
    redis_client = InMemoryCache()

def cache_get(key: str):
    """Retrieve string payload from cache."""
    try:
        data = redis_client.get(key)
        if data:
            return json.loads(data)
    except Exception as e:
        logger.error(f"Error reading from cache: {e}")
    return None

def cache_set(key: str, value, expire_seconds: int = 300):
    """Save serializable payload to cache."""
    try:
        payload = json.dumps(value)
        redis_client.set(key, payload, ex=expire_seconds)
    except Exception as e:
        logger.error(f"Error writing to cache: {e}")

def cache_delete(key: str):
    """Delete a key from cache."""
    try:
        redis_client.delete(key)
    except Exception as e:
        logger.error(f"Error deleting from cache: {e}")
