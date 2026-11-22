import secrets
from datetime import UTC, datetime, timedelta

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from dataclasses import dataclass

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

def create_refresh_token(subject: str) -> tuple[str, str, datetime]:
    """Retourne (jeton, jti, date d'expiration)."""
    settings = get_settings()
    jti = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
    payload = {"sub": subject, "exp": expires_at, "type": "refresh", "jti": jti}
    secret_key = settings.secret_key.get_secret_value()
    token = jwt.encode(payload, secret_key, algorithm=settings.algorithm)
    return token, jti, expires_at


def decode_refresh_token(token: str) -> tuple[str, str] | None:
    """Retourne (sujet, jti) ou None si le jeton est invalide."""
    settings = get_settings()
    try:
        secret_key = settings.secret_key.get_secret_value()
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[settings.algorithm],
            options={"require": ["exp", "sub", "jti"]},
        )
    except InvalidTokenError:
        return None
    subject, jti = payload.get("sub"), payload.get("jti")
    if payload.get("type") != "refresh" or not isinstance(subject, str) or not isinstance(jti, str):
        return None
    return subject, jti


@dataclass(frozen=True)
class WsTicketClaims:
    subject: str
    jti: str
    expires_at: datetime


def create_ws_ticket(subject: str) -> str:
    """Ticket de connexion WebSocket : très court, à usage unique (voir TicketStore)."""
    settings = get_settings()
    expire = datetime.now(UTC) + timedelta(seconds=settings.ws_ticket_ttl_seconds)
    payload = {"sub": subject, "exp": expire, "type": "ws", "jti": secrets.token_urlsafe(16)}
    return jwt.encode(
        payload, settings.secret_key.get_secret_value(), algorithm=settings.algorithm
    )


def decode_ws_ticket(token: str) -> WsTicketClaims | None:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
            options={"require": ["exp", "sub", "jti"]},
        )
    except InvalidTokenError:
        return None
    subject, jti = payload.get("sub"), payload.get("jti")
    if payload.get("type") != "ws" or not isinstance(subject, str) or not isinstance(jti, str):
        return None
    return WsTicketClaims(subject, jti, datetime.fromtimestamp(payload["exp"], UTC))