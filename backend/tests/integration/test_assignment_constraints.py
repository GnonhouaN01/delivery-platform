import pytest
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.core.permissions import RoleCode
from app.models import Assignment


@pytest.mark.parametrize("shared", ["driver", "vehicle", "delivery"])
def test_only_one_active_assignment_per_resource(
    db_session, create_delivery, create_driver, create_vehicle, create_user, shared
):
    admin = create_user(email="assigner@example.com", role_code=RoleCode.ADMIN)
    delivery1, delivery2 = create_delivery(), create_delivery()
    driver1 = create_driver(email="driver1@example.com")
    driver2 = create_driver(email="driver2@example.com")
    vehicle1 = create_vehicle(immatriculation="1111AA01")
    vehicle2 = create_vehicle(immatriculation="2222BB02")

    first = Assignment(
        delivery_id=delivery1.id, driver_id=driver1.id,
        vehicle_id=vehicle1.id, assigned_by_id=admin.id,
    )
    second = Assignment(
        delivery_id=(delivery1 if shared == "delivery" else delivery2).id,
        driver_id=(driver1 if shared == "driver" else driver2).id,
        vehicle_id=(vehicle1 if shared == "vehicle" else vehicle2).id,
        assigned_by_id=admin.id,
    )
    db_session.add(first)
    db_session.commit()
    db_session.add(second)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_ended_assignment_does_not_block_a_new_one(
    db_session, create_delivery, create_driver, create_vehicle, create_user
):
    admin = create_user(email="assigner@example.com", role_code=RoleCode.ADMIN)
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()

    first = Assignment(
        delivery_id=delivery.id, driver_id=driver.id,
        vehicle_id=vehicle.id, assigned_by_id=admin.id,
    )
    db_session.add(first)
    db_session.commit()
    first.ended_at = func.now()
    db_session.commit()

    db_session.add(
        Assignment(
            delivery_id=delivery.id, driver_id=driver.id,
            vehicle_id=vehicle.id, assigned_by_id=admin.id,
        )
    )
    db_session.commit()  # aucune erreur : la première affectation est terminée