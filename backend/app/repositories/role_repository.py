from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.role import Role


def get_by_code(session: Session, code: str) -> Role | None:
    return session.scalar(select(Role).where(Role.code == code))