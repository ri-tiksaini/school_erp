"""Offline TOTP 2FA helper for administrator accounts via pyotp."""

from __future__ import annotations


def generate_secret() -> str:
    """Generate a new base32 TOTP secret key."""
    import pyotp

    return str(pyotp.random_base32())


def provisioning_uri(secret: str, *, username: str, issuer: str = "School ERP") -> str:
    """Build an otpauth:// URI suitable for offline QR rendering."""
    import pyotp

    return str(pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=issuer))


def verify_code(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code with a 1-step clock-skew window."""
    import pyotp

    return bool(pyotp.TOTP(secret).verify(code.strip(), valid_window=1))
