from datetime import UTC, datetime, timedelta

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hash = PasswordHash.recommended()
DUMMY_HASH = password_hash.hash("dummypassword")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)


def create_access_token(subject: str, expires_delta: timedelta | None = None) -> str:
    settings = get_settings()
    expire = datetime.now(UTC) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload = {"sub": subject, "exp": expire, "type": "access"}
    secret_key = settings.secret_key.get_secret_value()
    return jwt.encode(payload, secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> str | None:
    """Retourne le sujet (id utilisateur en texte) ou None si le jeton est invalide."""
    settings = get_settings()
    try:
        secret_key = settings.secret_key.get_secret_value()
        payload = jwt.decode(token, secret_key, algorithms=[settings.algorithm])
    except InvalidTokenError:
        return None
    subject = payload.get("sub")
    if payload.get("type") != "access" or not isinstance(subject, str):
        return None
    return subject