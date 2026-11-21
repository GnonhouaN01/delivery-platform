from sqlalchemy import select
from sqlalchemy.orm import Session


def lock_row(session: Session, model, row_id: int) -> None:
    """Verrouille une ligne (SELECT ... FOR UPDATE) jusqu'à la fin de la transaction.

    Une autre transaction qui demande le même verrou attend. On ne sélectionne que
    l'identifiant : les relations chargées en jointure (lazy="joined") peuvent
    poser problème avec FOR UPDATE.
    """
    session.execute(select(model.id).where(model.id == row_id).with_for_update())