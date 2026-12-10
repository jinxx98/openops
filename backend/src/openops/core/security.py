"""API key generation and hashing.

Keys are 32 random bytes, so a fast hash (SHA-256) is enough: brute force is not
feasible, unlike with human passwords. Only the hash is ever stored.
"""

import hashlib
import secrets

KEY_PREFIX = "oo_"


def generate_api_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()
