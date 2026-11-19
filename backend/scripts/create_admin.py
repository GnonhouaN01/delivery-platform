import getpass
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.core.permissions import RoleCode
from app.core.security import hash_password
from app.models import Role, User

ROLES = {
    RoleCode.ADMIN.value: "Administrateur",
    RoleCode.MANAGER.value: "Gestionnaire / Exploitant",
    RoleCode.DRIVER.value: "Livreur",
}
MIN_PASSWORD_LENGTH = 12


def main() -> None:
    email = input("Email de l'administrateur : ").strip().lower()
    nom = input("Nom complet : ").strip()
    password = getpass.getpass("Mot de passe : ")
    confirmation = getpass.getpass("Confirmer le mot de passe : ")

    if not email or not nom:
        sys.exit("Email et nom obligatoires.")
    if password != confirmation:
        sys.exit("Les mots de passe ne correspondent pas.")
    if len(password) < MIN_PASSWORD_LENGTH:
        sys.exit(f"Mot de passe trop court (minimum {MIN_PASSWORD_LENGTH} caractères).")

    with Session(engine) as session:
        for code, libelle in ROLES.items():
            if session.scalar(select(Role).where(Role.code == code)) is None:
                session.add(Role(code=code, libelle=libelle))
        session.flush()

        if session.scalar(select(User).where(User.email == email)) is not None:
            sys.exit("Un compte avec cet email existe déjà.")

        admin_role = session.scalar(
            select(Role).where(Role.code == RoleCode.ADMIN.value)
        )
        session.add(
            User(
                nom=nom,
                email=email,
                password_hash=hash_password(password),
                role_id=admin_role.id,
            )
        )
        session.commit()
    print("Administrateur créé.")


if __name__ == "__main__":
    main()