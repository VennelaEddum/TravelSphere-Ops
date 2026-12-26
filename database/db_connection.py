
import sqlite3
import os

# Find the main project folder
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Default database file location
DB_PATH = os.path.join(BASE_DIR, "database", "travelspere.db")


def get_db_path() -> str:
    """
    Resolve the SQLite file path at call time.

    TRAVELSPHERE_DB_PATH (or DATABASE_PATH from .env) overrides the default so the
    automated tests can run against an isolated temporary database instead of the
    real development data.
    """
    override = os.getenv("TRAVELSPHERE_DB_PATH") or os.getenv("DATABASE_PATH")
    if override:
        return override if os.path.isabs(override) else os.path.join(BASE_DIR, override)
    return DB_PATH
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
    connection = sqlite3.connect(get_db_path(), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    # WAL allows readers to proceed while a writer holds the database and
    # persists in the DB header, so it only needs to be set once per file.
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    return connection
