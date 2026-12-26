import os
import secrets
import uuid
import bcrypt
import jwt
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any

# Load variables from a local .env file (never committed) when python-dotenv is available.
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
except ImportError:  # pragma: no cover - optional dependency
    pass

# The secret that used to be hardcoded in this file (and in .env.example) is public in the
# Git history, so it must never be accepted as a real signing key.
_LEAKED_DEFAULT_SECRETS = {
    "travelsphere-ops-jwt-secret-key-2026-secure-franchise-ops",
}


def _load_secret() -> str:
    configured = os.getenv("JWT_SECRET_KEY", "").strip()
    if configured and configured not in _LEAKED_DEFAULT_SECRETS and len(configured) >= 32:
        return configured
    if os.getenv("ENVIRONMENT", "development").lower() == "production":
        raise RuntimeError(
            "JWT_SECRET_KEY must be set to a unique random value of at least 32 characters in production."
        )
    # Development fallback: a random per-process key. Tokens simply stop working after a
    # restart, which is safe. Set JWT_SECRET_KEY in .env for stable sessions.
    print("[SECURITY] JWT_SECRET_KEY is not set (or is weak). Using a temporary random key; "
          "sessions will reset on restart. Generate one with: "
          "python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
    return secrets.token_urlsafe(48)


SECRET_KEY = _load_secret()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = int(os.getenv("ACCESS_TOKEN_EXPIRE_HOURS", "8"))


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token with a unique id (jti) so it can be revoked on logout."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta if expires_delta else timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode.update({"exp": expire, "iat": now})
    to_encode.setdefault("jti", uuid.uuid4().hex)
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate a JWT access token. Returns None if invalid or expired."""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        return None
