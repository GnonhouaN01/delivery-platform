from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from collections.abc import Callable
from app.core.database import get_session
from app.core.permissions import RoleCode
from app.core.security import decode_access_token
from app.models.user import User
from app.core.database import engine, get_session
from app.repositories import user_repository

SessionDep = Annotated[Session, Depends(get_session)]

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/v1/auth/login")
TokenDep = Annotated[str, Depends(oauth2_scheme)]


def get_current_user(token: TokenDep, session: SessionDep) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    subject = decode_access_token(token)
    if subject is None or not subject.isdigit():
        raise credentials_exception

    user = user_repository.get_by_id(session, int(subject))
    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive account")
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def require_roles(*allowed_roles: RoleCode):
    """Fabrique une dépendance qui n'accepte que les rôles indiqués (403 sinon)."""
    allowed = {role.value for role in allowed_roles}

    def checker(current_user: CurrentUserDep) -> User:
        if current_user.role.code not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions"
            )
        return current_user

    return checker


def get_session_factory() -> Callable[[], Session]:
    """Fabrique de sessions courtes, pour les connexions longues (WebSocket)."""
    return lambda: Session(engine)


SessionFactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]

require_admin = require_roles(RoleCode.ADMIN)
AdminDep = Annotated[User, Depends(require_admin)]

require_staff = require_roles(RoleCode.ADMIN, RoleCode.MANAGER)
require_driver = require_roles(RoleCode.DRIVER)

StaffDep = Annotated[User, Depends(require_staff)]
DriverUserDep = Annotated[User, Depends(require_driver)]