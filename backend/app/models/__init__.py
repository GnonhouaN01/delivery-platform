# Chaque nouveau modèle (User, Role, ...) sera importé ici au fil des UC,
# pour qu'Alembic le voie.

from app.models.base import Base
from app.models.role import Role
from app.models.user import User
from app.models.driver import Driver
from app.models.refresh_token import RefreshToken
from app.models.vehicle import Vehicle

__all__ = ["Base", "Role", "User", "RefreshToken", "Vehicle"]