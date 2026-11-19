# Chaque nouveau modèle (User, Role, ...) sera importé ici au fil des UC,
# pour qu'Alembic le voie.

from app.models.base import Base

__all__ = ["Base"]