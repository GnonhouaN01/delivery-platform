from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import DUMMY_HASH, create_access_token, verify_password
from app.repositories import user_repository
from app.schemas.auth import Token


def login(session: Session, email: str, password: str) -> Token:
    user = user_repository.get_by_email(session, email.strip().lower())

    if user is None:
        verify_password(password, DUMMY_HASH)  # même durée de réponse
        password_ok = False
    else:
        password_ok = verify_password(password, user.password_hash)

    if user is None or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Inactive account"
        )

    return Token(access_token=create_access_token(str(user.id)))