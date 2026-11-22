import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.models import Assignment
from app.models.enums import DeliveryStatus, DriverAvailability, VehicleStatus

LOCATIONS = "/api/v1/locations"
DRIVERS = "/api/v1/drivers"
FLEET = "/api/v1/fleet/locations"
DRIVER_EMAIL = "driver@example.com"


def ago(**delta) -> str:
    return (datetime.now(UTC) - timedelta(**delta)).isoformat()


def point(recorded_at=None, latitude=5.32, longitude=-4.01, accuracy_m=12.0, event_id=None):
    return {
        "client_event_id": str(event_id or uuid.uuid4()),
        "latitude": latitude,
        "longitude": longitude,
        "accuracy_m": accuracy_m,
        "recorded_at": recorded_at or ago(seconds=1),
    }


def send(client, headers, *points):
    return client.post(LOCATIONS, json={"points": list(points)}, headers=headers)


def history(client, headers, driver, **params):
    response = client.get(f"{DRIVERS}/{driver.id}/locations", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_driver_sends_positions_during_a_mission(client, create_mission, auth_headers, manager_headers):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    response = send(client, auth_headers(DRIVER_EMAIL), point())
    assert response.status_code == 200
    body = response.json()
    assert (body["accepted"], body["duplicates"], body["rejected"]) == (1, 0, [])
    assert body["send_interval_seconds"] == 30

    page = history(client, manager_headers, mission.driver)
    assert page["total"] == 1
    item = page["items"][0]
    assert item["delivery_id"] == mission.delivery.id
    assert (item["latitude"], item["longitude"], item["accuracy_m"]) == (5.32, -4.01, 12.0)


def test_resending_a_batch_creates_no_duplicates(client, create_mission, auth_headers, manager_headers):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    headers = auth_headers(DRIVER_EMAIL)
    batch = [point(ago(seconds=seconds)) for seconds in (30, 20, 10)]

    first = send(client, headers, *batch).json()
    assert (first["accepted"], first["duplicates"]) == (3, 0)
    again = send(client, headers, *batch).json()
    assert (again["accepted"], again["duplicates"]) == (0, 3)

    repeated = point(ago(seconds=5))  # même identifiant deux fois dans la même requête
    third = send(client, headers, repeated, repeated).json()
    assert (third["accepted"], third["duplicates"]) == (1, 1)
    assert history(client, manager_headers, mission.driver)["total"] == 4


def test_positions_outside_a_mission_are_refused(
    client, create_mission, auth_headers, manager_headers, monkeypatch
):
    pending = create_mission()  # AFFECTEE : mission non démarrée
    headers = auth_headers(DRIVER_EMAIL)
    event = uuid.uuid4()

    body = send(client, headers, point(event_id=event)).json()
    assert body["accepted"] == 0
    assert body["rejected"] == [{"client_event_id": str(event), "reason": "OUTSIDE_MISSION"}]
    assert history(client, manager_headers, pending.driver)["total"] == 0

    # Décision explicitement validée : suivi autorisé hors mission.
    monkeypatch.setattr(get_settings(), "track_outside_missions", True)
    assert send(client, headers, point()).json()["accepted"] == 1
    assert history(client, manager_headers, pending.driver)["items"][0]["delivery_id"] is None


def test_buffered_positions_are_attached_to_the_mission_they_were_recorded_in(
    client, db_session, create_driver, create_vehicle, create_delivery, auth_headers, manager_headers
):
    driver, vehicle = create_driver(), create_vehicle()
    delivery = create_delivery(status=DeliveryStatus.LIVREE)
    now = datetime.now(UTC)
    db_session.add(
        Assignment(
            delivery_id=delivery.id, driver_id=driver.id, vehicle_id=vehicle.id,
            assigned_by_id=delivery.created_by_id,
            started_at=now - timedelta(minutes=30), ended_at=now - timedelta(minutes=10),
        )
    )
    db_session.commit()
    during, after = point(ago(minutes=20)), point(ago(minutes=5))

    body = send(client, auth_headers(DRIVER_EMAIL), during, after).json()
    assert body["accepted"] == 1
    assert body["rejected"] == [
        {"client_event_id": after["client_event_id"], "reason": "OUTSIDE_MISSION"}
    ]
    assert history(client, manager_headers, driver)["items"][0]["delivery_id"] == delivery.id


def test_inconsistent_positions_are_rejected_one_by_one(client, create_mission, auth_headers):
    create_mission(status=DeliveryStatus.EN_COURS)
    cases = {
        "ok": point(),
        "bad_latitude": point(latitude=91.0),
        "bad_longitude": point(longitude=-181.0),
        "bad_accuracy": point(accuracy_m=-5.0),
        "future": point(recorded_at=(datetime.now(UTC) + timedelta(hours=1)).isoformat()),
        "too_old": point(recorded_at=ago(days=31)),
    }
    body = send(client, auth_headers(DRIVER_EMAIL), *cases.values()).json()

    assert body["accepted"] == 1
    reasons = {item["client_event_id"]: item["reason"] for item in body["rejected"]}
    assert reasons == {
        cases["bad_latitude"]["client_event_id"]: "INVALID_COORDINATES",
        cases["bad_longitude"]["client_event_id"]: "INVALID_COORDINATES",
        cases["bad_accuracy"]["client_event_id"]: "INVALID_ACCURACY",
        cases["future"]["client_event_id"]: "IN_THE_FUTURE",
        cases["too_old"]["client_event_id"]: "TOO_OLD",
    }


def test_malformed_requests_are_422(client, create_mission, auth_headers):
    create_mission(status=DeliveryStatus.EN_COURS)
    headers = auth_headers(DRIVER_EMAIL)
    valid = point()
    bodies = [
        {},
        {"points": []},
        {"points": [point() for _ in range(101)]},
        {"points": [{**valid, "recorded_at": "2030-01-01T10:00:00"}]},  # sans fuseau
        {"points": [{**valid, "client_event_id": "pas-un-uuid"}]},
        {"points": [{**valid, "extra": 1}]},
        {"points": [{k: v for k, v in valid.items() if k != "client_event_id"}]},
    ]
    for body in bodies:
        assert client.post(LOCATIONS, json=body, headers=headers).status_code == 422


def test_only_drivers_can_send_positions(client, manager_headers, create_user, auth_headers):
    assert send(client, manager_headers, point()).status_code == 403
    assert client.post(LOCATIONS, json={"points": [point()]}).status_code == 401
    create_user(email="noprofile@example.com")  # rôle livreur, sans fiche livreur
    assert send(client, auth_headers("noprofile@example.com"), point()).status_code == 404


def test_staff_reads_the_position_history(client, create_mission, create_location, manager_headers, auth_headers):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    now = datetime.now(UTC)
    for minutes in (30, 20, 10):
        create_location(mission.driver, mission.delivery, recorded_at=now - timedelta(minutes=minutes))
    create_location(mission.driver, None, recorded_at=now - timedelta(minutes=40))

    page = history(client, manager_headers, mission.driver)
    assert page["total"] == 4
    recorded = [item["recorded_at"] for item in page["items"]]
    assert recorded == sorted(recorded, reverse=True)  # la plus récente d'abord

    assert history(client, manager_headers, mission.driver, delivery_id=mission.delivery.id)["total"] == 3
    since = (now - timedelta(minutes=25)).isoformat()
    until = (now - timedelta(minutes=15)).isoformat()
    assert history(client, manager_headers, mission.driver, date_from=since)["total"] == 2
    assert history(client, manager_headers, mission.driver, date_from=since, date_to=until)["total"] == 1
    assert len(history(client, manager_headers, mission.driver, limit=2)["items"]) == 2

    url = f"{DRIVERS}/{mission.driver.id}/locations"
    assert client.get(url, params={"date_from": until, "date_to": since}, headers=manager_headers).status_code == 422
    assert client.get(url, params={"date_from": "2030-01-01T00:00:00"}, headers=manager_headers).status_code == 422
    assert client.get(url, params={"limit": 1000}, headers=manager_headers).status_code == 422
    assert client.get(url, params={"inconnu": "x"}, headers=manager_headers).status_code == 422
    assert client.get(f"{DRIVERS}/999999/locations", headers=manager_headers).status_code == 404
    assert client.get(url, headers=auth_headers(DRIVER_EMAIL)).status_code == 403
    assert client.get(url).status_code == 401


def test_fleet_shows_the_latest_recent_position_of_each_active_mission(
    client, db_session, create_mission, create_driver, create_vehicle, create_location, manager_headers
):
    now = datetime.now(UTC)

    def mission_for(email, plate, status=DeliveryStatus.EN_COURS):
        return create_mission(
            driver=create_driver(email=email, availability=DriverAvailability.BUSY),
            vehicle=create_vehicle(immatriculation=plate, status=VehicleStatus.ASSIGNED),
            status=status,
        )

    fresh = mission_for("fresh@example.com", "1111AA01")
    create_location(fresh.driver, fresh.delivery, latitude=5.30, longitude=-4.00,
                    recorded_at=now - timedelta(minutes=5))
    create_location(fresh.driver, fresh.delivery, latitude=5.31, longitude=-4.01,
                    recorded_at=now - timedelta(seconds=10))

    stale = mission_for("stale@example.com", "2222BB02")
    create_location(stale.driver, stale.delivery, recorded_at=now - timedelta(minutes=10))

    not_started = mission_for("pending@example.com", "3333CC03", status=DeliveryStatus.AFFECTEE)
    create_location(not_started.driver, not_started.delivery, recorded_at=now - timedelta(seconds=5))

    finished = mission_for("done@example.com", "4444DD04")
    finished.assignment.started_at = now - timedelta(minutes=30)
    finished.assignment.ended_at = now - timedelta(minutes=5)
    db_session.commit()
    create_location(finished.driver, finished.delivery, recorded_at=now - timedelta(seconds=5))

    body = client.get(FLEET, headers=manager_headers).json()
    assert body["stale_after_seconds"] == 120
    assert body["generated_at"]
    items = {item["driver_id"]: item for item in body["items"]}
    assert set(items) == {fresh.driver.id}  # ni ancienne, ni mission non démarrée, ni terminée
    item = items[fresh.driver.id]
    assert (item["latitude"], item["longitude"]) == (5.31, -4.01)  # la plus récente
    assert item["is_recent"] is True
    assert 5 <= item["age_seconds"] <= 60
    assert item["delivery_reference"] == fresh.delivery.reference
    assert item["driver_nom"] == "Test User"

    everything = client.get(FLEET, params={"include_stale": "true"}, headers=manager_headers).json()
    with_stale = {item["driver_id"]: item for item in everything["items"]}
    assert set(with_stale) == {fresh.driver.id, stale.driver.id}
    assert with_stale[stale.driver.id]["is_recent"] is False
    assert with_stale[stale.driver.id]["age_seconds"] >= 600


def test_fleet_is_restricted_to_staff_and_validates_parameters(client, create_mission, auth_headers, manager_headers):
    create_mission(status=DeliveryStatus.EN_COURS)
    assert client.get(FLEET, headers=auth_headers(DRIVER_EMAIL)).status_code == 403
    assert client.get(FLEET).status_code == 401
    assert client.get(FLEET, params={"limit": 1000}, headers=manager_headers).status_code == 422
    assert client.get(FLEET, params={"inconnu": "x"}, headers=manager_headers).status_code == 422