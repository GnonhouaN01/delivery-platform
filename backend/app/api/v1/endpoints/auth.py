from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUserDep, SessionDep
from app.schemas.auth import Token
from app.schemas.user import UserRead
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
) -> Token:
    # Le champ "username" du formulaire OAuth2 contient l'adresse e-mail.
    return auth_service.login(session, form_data.username, form_data.password)


@router.get("/me")
def read_me(current_user: CurrentUserDep) -> UserRead:
    return current_user