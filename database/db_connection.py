
import sqlite3
import os

# Find the main project folder
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Default database file location
_DEFAULT_DB_PATH = os.path.join(BASE_DIR, "database", "travelspere.db")
DB_PATH = _DEFAULT_DB_PATH


def get_db_path() -> str:
    """
    Resolve the SQLite file path at call time.

    Priority:
    1. TRAVELSPHERE_DB_PATH env var (explicit test override)
    2. Monkeypatched db_connection.DB_PATH (used by unittest suites)
    3. DATABASE_PATH env var (from .env in normal runtime)
    4. Default travelspere.db path
    """
    explicit_test_override = os.getenv("TRAVELSPHERE_DB_PATH")
    if explicit_test_override:
        return explicit_test_override if os.path.isabs(explicit_test_override) else os.path.join(BASE_DIR, explicit_test_override)
    if DB_PATH != _DEFAULT_DB_PATH:
        return DB_PATH
    env_override = os.getenv("DATABASE_PATH")
    if env_override:
        return env_override if os.path.isabs(env_override) else os.path.join(BASE_DIR, env_override)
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


# Synthetic performance/expense demo records (seed_data.py). Separate from
# SEED_DEMO_ACCOUNTS so operators can choose accounts vs. financial fixtures.
DEMO_DATA_ENV_VAR = "SEED_DEMO_DATA"


def demo_data_enabled() -> bool:
    """Return True only when demo financial data seeding is explicitly
    requested outside production. Accepts 1/true/yes/on (case-insensitive).
    Defaults to False; never inferred from DEBUG."""
    environment = os.getenv("ENVIRONMENT", "development").strip().lower()
    if environment in _PRODUCTION_ENVIRONMENTS:
        return False
    return os.getenv(DEMO_DATA_ENV_VAR, "").strip().lower() in _DEMO_SEED_TRUTHY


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
