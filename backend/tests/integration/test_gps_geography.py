import pytest
from sqlalchemy import text


def test_geography_column_is_generated_with_longitude_first(db_session, create_driver, create_location):
    location = create_location(create_driver(), latitude=5.3200, longitude=-4.0100)
    x, y = db_session.execute(
        text("SELECT ST_X(CAST(geog AS geometry)), ST_Y(CAST(geog AS geometry)) "
             "FROM gps_locations WHERE id = :id"),
        {"id": location.id},
    ).one()
    # PostGIS : X = longitude, Y = latitude (jamais l'inverse).
    assert (x, y) == pytest.approx((-4.0100, 5.3200))


def test_proximity_is_measured_in_meters(db_session, create_driver, create_location):
    driver = create_driver()
    first = create_location(driver, latitude=5.3200, longitude=-4.0100)
    second = create_location(driver, latitude=5.3210, longitude=-4.0100)  # ≈ 111 m au nord

    query = text(
        "SELECT ST_DWithin(a.geog, b.geog, :radius) "
        "FROM gps_locations a, gps_locations b WHERE a.id = :a AND b.id = :b"
    )
    params = {"a": first.id, "b": second.id}
    assert db_session.execute(query, {**params, "radius": 200}).scalar() is True
    assert db_session.execute(query, {**params, "radius": 50}).scalar() is False