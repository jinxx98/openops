from openops.core.passwords import hash_password, verify_password


def test_round_trip() -> None:
    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "correct horse battery staple")


def test_wrong_password() -> None:
    assert not verify_password(hash_password("right"), "wrong")


def test_malformed_hash_is_false() -> None:
    assert not verify_password("not-a-hash", "anything")
    assert not verify_password("", "anything")
