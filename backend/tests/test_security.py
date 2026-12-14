import hashlib

from openops.core.security import generate_api_key, hash_api_key


def test_key_format() -> None:
    first, second = generate_api_key(), generate_api_key()
    assert first.startswith("oo_")
    assert len(first) >= 43
    assert first != second


def test_hash_is_sha256_hex() -> None:
    assert hash_api_key("oo_example") == hashlib.sha256(b"oo_example").hexdigest()
    assert len(hash_api_key("oo_example")) == 64
