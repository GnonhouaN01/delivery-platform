from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUserDep, SessionDep
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.schemas.auth import RefreshRequest, Token
from app.schemas.user import UserRead
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
@limiter.limit(get_settings().login_rate_limit)  # doit rester SOUS @router.post
def login(
    request: Request,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
) -> Token:
    client_ip = request.client.host if request.client else None
    return auth_service.login(session, form_data.username, form_data.password, client_ip)


@router.post("/refresh")
def refresh(body: RefreshRequest, session: SessionDep) -> Token:
    return auth_service.refresh(session, body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: RefreshRequest, session: SessionDep) -> None:
    auth_service.logout(session, body.refresh_token)


@router.get("/me")
def read_me(current_user: CurrentUserDep) -> UserRead:
    return current_user