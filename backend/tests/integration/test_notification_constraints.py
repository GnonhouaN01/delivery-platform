import pytest
from sqlalchemy.exc import IntegrityError


def test_the_same_user_and_key_cannot_be_duplicated(db_session, create_user, create_notification):
    user = create_user()
    create_notification(user, dedupe_key="late:1:100")
    with pytest.raises(IntegrityError):
        create_notification(user, dedupe_key="late:1:100")
    db_session.rollback()


def test_other_users_and_missing_keys_are_not_constrained(db_session, create_user, create_notification):
    alice = create_user(email="alice@example.com")
    bob = create_user(email="bob@example.com")
    create_notification(alice, dedupe_key="late:1:100")
    create_notification(bob, dedupe_key="late:1:100")  # autre destinataire : accepté
    create_notification(alice)  # sans clé
    create_notification(alice)  # plusieurs lignes sans clé (NULL) : acceptées