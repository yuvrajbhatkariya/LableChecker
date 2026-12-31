"""Password hashing (scrypt) and signed bearer tokens using Python stdlib only."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from app.config import settings


def hash_password(password: str) -> str:
    """Return a salted scrypt hash suitable for persistent storage."""
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${salt}${base64.urlsafe_b64encode(digest).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a password against a stored scrypt hash."""
    try:
        scheme, salt, encoded = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        expected = base64.urlsafe_b64decode(encoded.encode("ascii"))
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt.encode("utf-8"),
            n=2**14,
            r=8,
            p=1,
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:  # noqa: BLE001
        return False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode((raw + padding).encode("ascii"))


def create_access_token(
    *,
    user_id: str,
    email: str,
    ttl_hours: int | None = None,
) -> str:
    """Create an HMAC-SHA256 signed bearer token (JWT-compatible HS256 format)."""
    now = int(time.time())
    exp = now + int((ttl_hours or settings.auth_token_ttl_hours) * 3600)
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps({"sub": user_id, "email": email, "iat": now, "exp": exp}).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(
        settings.auth_secret_key.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Verify signature and expiration; return claims dict or None if invalid."""
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig_b64 = _b64url_encode(
            hmac.new(
                settings.auth_secret_key.encode("utf-8"),
                signing_input,
                hashlib.sha256,
            ).digest()
        )
        if not hmac.compare_digest(expected_sig_b64, sig_b64):
            return None
        claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if not isinstance(claims, dict):
            return None
        exp = claims.get("exp")
        if not isinstance(exp, int) or exp < int(time.time()):
            return None
        if not isinstance(claims.get("sub"), str) or not claims["sub"]:
            return None
        return claims
    except Exception:  # noqa: BLE001
        return None


def verify_google_id_token(token: str, *, client_id: str) -> dict[str, Any]:
    """Verify a Google OAuth2 ID token and return normalized profile claims.

    Raises ValueError if the token is invalid, expired, wrong audience,
    or lacks a verified email address.
    """
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    if not token or not token.strip():
        raise ValueError("Missing Google ID token.")
    if not client_id or not client_id.strip():
        raise ValueError("Google OAuth client ID is not configured.")

    claims = google_id_token.verify_oauth2_token(
        token.strip(),
        google_requests.Request(),
        audience=client_id.strip(),
    )
    if not isinstance(claims, dict):
        raise ValueError("Invalid Google token payload.")

    issuer = str(claims.get("iss") or "")
    if issuer not in {"accounts.google.com", "https://accounts.google.com"}:
        raise ValueError("Invalid Google token issuer.")

    email = str(claims.get("email") or "").strip().lower()
    if not email:
        raise ValueError("Google account did not share an email address.")
    if claims.get("email_verified") is not True:
        raise ValueError("Google email address is not verified.")

    name = str(claims.get("name") or "").strip() or email.split("@", 1)[0]
    return {
        "email": email,
        "name": name[:160],
        "sub": str(claims.get("sub") or ""),
    }
