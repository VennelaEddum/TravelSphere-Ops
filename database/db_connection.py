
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


# Function to connect to the database
def get_connection():
    connection = sqlite3.connect(get_db_path())
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection
