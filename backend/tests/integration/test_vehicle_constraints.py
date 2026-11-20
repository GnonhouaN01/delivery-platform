import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Vehicle
from app.models.enums import VehicleStatus, VehicleType


def test_database_rejects_non_positive_capacity(db_session):
    db_session.add(
        Vehicle(
            immatriculation="ZZ999ZZ",
            marque="X",
            modele="Y",
            type=VehicleType.CAR,
            capacity_kg=0,
            status=VehicleStatus.AVAILABLE,
            is_active=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()