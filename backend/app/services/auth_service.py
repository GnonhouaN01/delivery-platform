import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    verify_password,
)
from app.models.user import User
from app.repositories import refresh_token_repository, user_repository
from app.schemas.auth import Token

logger = logging.getLogger(__name__)


def _issue_tokens(session: Session, user: User) -> Token:
    access_token = create_access_token(str(user.id))
    refresh_token, jti, expires_at = create_refresh_token(str(user.id))
    refresh_token_repository.add(session, jti=jti, user_id=user.id, expires_at=expires_at)
    session.commit()
    return Token(access_token=access_token, refresh_token=refresh_token)


def login(session: Session, email: str, password: str, client_ip: str | None = None) -> Token:
    user = user_repository.get_by_email(session, email.strip().lower())

    if user is None:
        verify_password(password, DUMMY_HASH)  # même durée de réponse
        password_ok = False
    else:
        password_ok = verify_password(password, user.password_hash)

    if user is None or not password_ok:
        logger.warning("login_failed ip=%s", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        logger.warning("login_inactive user_id=%s ip=%s", user.id, client_ip)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive account")

    logger.info("login_success user_id=%s ip=%s", user.id, client_ip)
    return _issue_tokens(session, user)


def refresh(session: Session, refresh_token: str) -> Token:
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    decoded = decode_refresh_token(refresh_token)
    if decoded is None:
        raise invalid
    subject, jti = decoded

    stored = refresh_token_repository.get_by_jti(session, jti)
    if stored is None or not subject.isdigit() or stored.user_id != int(subject):
        raise invalid

    if stored.revoked_at is not None:
        # Jeton déjà utilisé ou révoqué : possible vol, on coupe toutes les sessions.
        logger.warning("refresh_reuse_detected user_id=%s", stored.user_id)
        refresh_token_repository.revoke_all_for_user(session, stored.user_id)
        session.commit()
        raise invalid

    user = user_repository.get_by_id(session, stored.user_id)
    if user is None or not user.is_active:
        raise invalid

    refresh_token_repository.revoke(stored)
    return _issue_tokens(session, user)


def logout(session: Session, refresh_token: str) -> None:
    decoded = decode_refresh_token(refresh_token)
    if decoded is None:
        return  # idempotent : rien à révoquer
    stored = refresh_token_repository.get_by_jti(session, decoded[1])
    if stored is not None and stored.revoked_at is None:
        refresh_token_repository.revoke(stored)
        session.commit()
        logger.info("logout user_id=%s", stored.user_id)