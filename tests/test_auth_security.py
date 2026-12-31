"""Unit tests for password hashing, bearer tokens, and Google ID token verification."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_google_id_token,
    verify_password,
)


def test_password_hash_and_verify() -> None:
    hashed = hash_password("StrongPass123!")
    assert hashed.startswith("scrypt$")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    # OAuth sentinel must never match any password
    assert verify_password("oauth:google", "oauth:google") is False


def test_access_token_roundtrip_and_tamper_rejection() -> None:
    token = create_access_token(user_id="user-123", email="test@example.com", ttl_hours=1)
    claims = decode_access_token(token)
    assert claims is not None
    assert claims["sub"] == "user-123"
    assert claims["email"] == "test@example.com"

    # Tampered signature must fail verification
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    assert decode_access_token(tampered) is None


def test_expired_token_rejected() -> None:
    expired = create_access_token(user_id="u1", email="a@b.com", ttl_hours=-1)
    assert decode_access_token(expired) is None


def test_verify_google_id_token_valid() -> None:
    fake_claims = {
        "iss": "https://accounts.google.com",
        "sub": "google-uid-42",
        "email": "User@Gmail.com",
        "email_verified": True,
        "name": "Test User",
    }
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=fake_claims):
        result = verify_google_id_token("dummy-id-token", client_id="web-client.apps.googleusercontent.com")
    assert result == {
        "email": "user@gmail.com",
        "name": "Test User",
        "sub": "google-uid-42",
    }


def test_verify_google_id_token_rejects_unverified_or_bad_issuer() -> None:
    unverified = {
        "iss": "accounts.google.com",
        "sub": "1",
        "email": "u@gmail.com",
        "email_verified": False,
    }
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=unverified):
        with pytest.raises(ValueError, match="not verified"):
            verify_google_id_token("tok", client_id="cid")

    bad_issuer = {
        "iss": "https://evil.example.com",
        "sub": "1",
        "email": "u@gmail.com",
        "email_verified": True,
    }
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=bad_issuer):
        with pytest.raises(ValueError, match="issuer"):
            verify_google_id_token("tok", client_id="cid")
