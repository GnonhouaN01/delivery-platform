import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Address


@pytest.mark.parametrize(
    "latitude, longitude",
    [(100.0, 0.0), (0.0, 200.0), (5.3, None), (None, -4.0)],
)
def test_database_rejects_invalid_coordinates(db_session, latitude, longitude):
    db_session.add(
        Address(
            libelle="X",
            adresse="Adresse de test",
            latitude=latitude,
            longitude=longitude,
            is_active=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()