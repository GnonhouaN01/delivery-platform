from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import GPSLocation
from app.services import location_service


def test_purge_removes_only_expired_positions(db_session, create_driver, create_location):
    driver = create_driver()
    now = datetime.now(UTC)
    create_location(driver, recorded_at=now - timedelta(days=31))
    keep = create_location(driver, recorded_at=now - timedelta(days=29))

    assert location_service.purge_expired_locations(db_session) == 1
    assert db_session.scalars(select(GPSLocation.id)).all() == [keep.id]