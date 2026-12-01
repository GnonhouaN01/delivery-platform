from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.refresh_token import RefreshToken


def add(session: Session, jti: str, user_id: int, expires_at: datetime) -> RefreshToken:
    token = RefreshToken(jti=jti, user_id=user_id, expires_at=expires_at)
    session.add(token)
    return token


def get_by_jti_for_update(session: Session, jti: str) -> RefreshToken | None:
    return session.scalar(
        select(RefreshToken)
        .where(RefreshToken.jti == jti)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def revoke(token: RefreshToken) -> None:
    token.revoked_at = datetime.now(UTC)


def revoke_all_for_user(session: Session, user_id: int) -> None:
    session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
