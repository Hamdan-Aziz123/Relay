"""Passwords, secret tokens and the password policy.

Passwords
    Stored only as Argon2id hashes (a slow, salted, one-way function designed for
    passwords). We can check a password but can never read it back.

Tokens (sessions, invitations, password resets)
    A token is 32 random bytes, shown to the user once (in a cookie or an email
    link). The database keeps only its SHA-256 hash, so a leaked database backup
    cannot be used to sign in or accept an invitation.

Password policy (Signup board)
    At least 12 characters, one number, one symbol, and not your email.
"""

import contextlib
import hashlib
import hmac
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128


def _make_hasher() -> PasswordHasher:
    if get_settings().app_env == "test":
        # Unit tests hash hundreds of passwords; use cheap settings there only.
        return PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    return PasswordHasher()  # library defaults (Argon2id, RFC 9106 low-memory profile)


_hasher = _make_hasher()
# Checked when an email is unknown, so "unknown email" and "wrong password"
# take the same time and can't be told apart by timing.
_DUMMY_HASH = _hasher.hash("relay-dummy-password-for-timing-1!")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        with contextlib.suppress(VerificationError):
            _hasher.verify(_DUMMY_HASH, password)
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def password_problems(password: str, email: str | None = None) -> list[str]:
    """Return what is wrong with a new password (empty list = acceptable)."""
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"Use at most {MAX_PASSWORD_LENGTH} characters.")
    if not re.search(r"\d", password):
        problems.append("Add at least one number.")
    if not re.search(r"[^A-Za-z0-9\s]", password):
        problems.append("Add at least one symbol, like ! or #.")
    if email:
        lowered = password.lower()
        local_part = email.split("@", 1)[0].lower()
        if email.lower() in lowered or (len(local_part) >= 4 and local_part in lowered):
            problems.append("Don't use your email address in your password.")
    return problems


def new_token() -> str:
    """A random, URL-safe secret (256 bits)."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """SHA-256 of a token. Tokens are long and random, so a fast hash is safe here."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_match(a: str, b: str) -> bool:
    """Compare secrets in constant time."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def normalize_email(email: str) -> str:
    return email.strip().lower()
