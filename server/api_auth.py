"""HS256 JWT token issuance and verification for LAN desktop clients."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from typing import Any

from core.exceptions import PermissionDenied
from models.user import User


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def create_access_token(
    user: User,
    *,
    secret: str,
    expires_minutes: int = 480,
) -> str:
    """Issue a signed HS256 JWT carrying user ID, username, and role."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role_code.value,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    try:
        import jwt

        return str(jwt.encode(payload, secret, algorithm="HS256"))
    except ImportError:
        header_b64 = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
        payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def verify_access_token(token: str, *, secret: str) -> dict[str, Any]:
    """Validate an HS256 JWT signature and expiry, returning its claims or raising PermissionDenied."""
    if not token or token.count(".") != 2:
        raise PermissionDenied("Missing or malformed authorization token.")
    try:
        import jwt

        return dict(jwt.decode(token, secret, algorithms=["HS256"]))
    except ImportError:
        header_b64, payload_b64, sig_b64 = token.split(".")
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        try:
            actual_sig = _b64url_decode(sig_b64)
        except Exception as exc:
            raise PermissionDenied("Invalid token signature encoding.") from exc
        if not hmac.compare_digest(actual_sig, expected_sig):
            raise PermissionDenied("Invalid token signature.")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
            raise PermissionDenied("Session token has expired.")
        return dict(payload)
    except Exception as exc:
        raise PermissionDenied(f"Invalid or expired token: {exc}") from exc
