from datetime import timedelta

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_hash_and_verify_password():
    hashed = hash_password("Un-Mot-De-Passe-12")
    assert hashed != "Un-Mot-De-Passe-12"
    assert verify_password("Un-Mot-De-Passe-12", hashed)
    assert not verify_password("mauvais", hashed)


def test_access_token_roundtrip():
    assert decode_access_token(create_access_token("42")) == "42"


def test_expired_token_is_rejected():
    token = create_access_token("42", expires_delta=timedelta(seconds=-1))
    assert decode_access_token(token) is None


def test_garbage_token_is_rejected():
    assert decode_access_token("not-a-jwt") is None