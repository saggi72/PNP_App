"""Engineer PIN: salted PBKDF2 hash kept in the user preferences, never the PIN itself."""
from __future__ import annotations

import hashlib
import hmac
import os
import re

DEFAULT_ENGINEER_PIN = "1234"
PIN_ENV_VAR = "PNP_ENGINEER_PIN"
PIN_PATTERN = re.compile(r"^\d{4,12}$")
ITERATIONS = 200_000
SCHEME = "pbkdf2_sha256"


def valid_pin(pin: str) -> bool:
    """4 to 12 digits (works on a touch keypad)."""
    return bool(PIN_PATTERN.match(pin))


def hash_pin(pin: str, salt: bytes | None = None, iterations: int = ITERATIONS) -> str:
    """``pbkdf2_sha256$<iterations>$<salt hex>$<hash hex>``."""
    salt = salt if salt is not None else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, iterations)
    return f"{SCHEME}${iterations}${salt.hex()}${digest.hex()}"


def verify_pin(pin: str, stored: str) -> bool:
    """Constant-time check of ``pin`` against a stored hash; False for a malformed hash."""
    try:
        scheme, iterations, salt_hex, digest_hex = stored.split("$")
        if scheme != SCHEME:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", pin.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def check_pin(pin: str, stored_hash: str) -> bool:
    """Stored hash first, else the ``PNP_ENGINEER_PIN`` variable, else the factory PIN."""
    if stored_hash:
        return verify_pin(pin, stored_hash)
    expected = os.environ.get(PIN_ENV_VAR) or DEFAULT_ENGINEER_PIN
    return hmac.compare_digest(pin.encode("utf-8"), expected.encode("utf-8"))


def uses_factory_pin(stored_hash: str) -> bool:
    """True while the engineer PIN is still the factory default."""
    return not stored_hash and not os.environ.get(PIN_ENV_VAR)
