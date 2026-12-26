"""Cryptographic helpers. Small on purpose: every function here is covered by tests.

- Contact details (email / phone) are stored AES-256-GCM encrypted. Lookups use a keyed HMAC "blind index"
  so the database never needs the plaintext to find an account.
- OTPs, session tokens and sign-up tickets are stored only as keyed hashes; the raw values exist only in
  transit to the user.
- Optional passwords use Argon2id.
"""
import base64
import hashlib
import hmac
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import settings

_ENC_KEY = hmac.new(settings.data_key, b"lifethread/field-encryption/v1", hashlib.sha256).digest()
_IDX_KEY = hmac.new(settings.data_key, b"lifethread/blind-index/v1", hashlib.sha256).digest()
_TOK_KEY = hmac.new(settings.data_key, b"lifethread/token-hash/v1", hashlib.sha256).digest()
_ph = PasswordHasher()  # Argon2id with library defaults (OWASP-aligned)


def encrypt(plaintext: str, aad: bytes = b"") -> str:
    nonce = secrets.token_bytes(12)
    ct = AESGCM(_ENC_KEY).encrypt(nonce, plaintext.encode(), aad)
    return "v1:" + base64.b64encode(nonce + ct).decode()


def decrypt(token: str, aad: bytes = b"") -> str:
    assert token.startswith("v1:")
    raw = base64.b64decode(token[3:])
    return AESGCM(_ENC_KEY).decrypt(raw[:12], raw[12:], aad).decode()


def blind_index(value: str) -> str:
    return hmac.new(_IDX_KEY, value.encode(), hashlib.sha256).hexdigest()


def token_hash(value: str) -> str:
    return hmac.new(_TOK_KEY, value.encode(), hashlib.sha256).hexdigest()


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def new_otp() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def check_password(stored: str | None, pw: str) -> bool:
    if not stored:
        _ph.hash(pw)  # spend similar time either way
        return False
    try:
        return _ph.verify(stored, pw)
    except (VerificationError, InvalidHashError):
        return False


# ── contacts ──────────────────────────────────────────────────────────────────
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")


def normalize_contact(raw: str) -> tuple[str, str]:
    """Returns (kind, normalized). Raises ValueError for anything that isn't an email or Indian mobile."""
    s = raw.strip()
    if "@" in s:
        s = s.lower()
        if not EMAIL.match(s):
            raise ValueError("Enter a valid email address.")
        return "email", s
    digits = re.sub(r"[\s\-()]", "", s)
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("0091"):
        digits = digits[4:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Enter a valid 10-digit Indian mobile number or an email.")
    return "phone", "+91" + digits


def mask(kind: str, value: str) -> str:
    if kind == "email":
        local, _, domain = value.partition("@")
        return (local[:2] + "•" * max(1, len(local) - 2)) + "@" + domain
    return value[:3] + " ••••• " + value[-3:]


COMMON = {"password", "password1", "123456789", "1234567890", "qwertyuiop", "iloveyou12", "lifethread",
          "letmein123", "welcome123", "admin12345", "india12345", "password123"}


def password_problem(pw: str) -> str | None:
    if len(pw) < 10:
        return "Use at least 10 characters."
    if len(pw) > 128:
        return "Use at most 128 characters."
    if pw.lower() in COMMON or len(set(pw)) < 4:
        return "That password is too easy to guess."
    return None
