import hashlib
import hmac
import secrets
import time
import base64
import json
from typing import Optional, Dict, Any

SESSION_SECRET = secrets.token_hex(32)

def hash_password(password: str, salt: Optional[str] = None) -> str:
    """PBKDF2-HMAC-SHA256 password hashing."""
    if not salt:
        salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${key.hex()}"

def verify_password(password: str, stored_hash: str) -> bool:
    """Verifies password against stored PBKDF2 hash."""
    try:
        salt, expected_hex = stored_hash.split("$", 1)
        key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return hmac.compare_digest(key.hex(), expected_hex)
    except Exception:
        return False

def generate_api_key(prefix: str = "aeth") -> str:
    """Generates a secure cryptographically random API key for agents."""
    token = secrets.token_urlsafe(32)
    return f"{prefix}_{token}"

def hash_api_key(api_key: str) -> str:
    """SHA-256 digest of API key for storage."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()

def create_session_token(user_data: Dict[str, Any]) -> str:
    """Creates a cryptographically signed HMAC session token carrying tenant role and client_id."""
    payload = {
        "username": user_data.get("username"),
        "role": user_data.get("role", "admin"),
        "client_id": user_data.get("client_id"),
        "exp": time.time() + 86400 # 24h
    }
    raw = base64.b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8")
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"

def verify_session_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    """Verifies HMAC session token and checks expiry."""
    if not token or "." not in token:
        return None
    try:
        raw, sig = token.split(".", 1)
        expected_sig = hmac.new(SESSION_SECRET.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(base64.b64decode(raw.encode("utf-8")).decode("utf-8"))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None
