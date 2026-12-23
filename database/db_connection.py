
import sqlite3
import os

# Find the main project folder
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Database file location
DB_PATH = os.path.join(BASE_DIR, "database", "travelspere.db")

# Demo accounts and demo fixtures are opt-in only. They must never be seeded
# automatically, and they are hard-blocked when ENVIRONMENT is production.
DEMO_SEED_ENV_VAR = "SEED_DEMO_ACCOUNTS"
_PRODUCTION_ENVIRONMENTS = {"prod", "production"}
_DEMO_SEED_TRUTHY = {"1", "true", "yes", "on"}


def demo_seed_enabled() -> bool:
    """Return True only when demo seeding is explicitly requested outside production."""
    environment = os.getenv("ENVIRONMENT", "development").strip().lower()
    if environment in _PRODUCTION_ENVIRONMENTS:
        return False
    return os.getenv(DEMO_SEED_ENV_VAR, "").strip().lower() in _DEMO_SEED_TRUTHY


# Function to connect to the database
def get_connection():
    # timeout + busy_timeout keep reads/writes from failing with
    # "database is locked" while another process holds a write transaction
    # (e.g. the legacy Streamlit app or a concurrent request).
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    # WAL allows readers to proceed while a writer holds the database and
    # persists in the DB header, so it only needs to be set once per file.
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    return connection
