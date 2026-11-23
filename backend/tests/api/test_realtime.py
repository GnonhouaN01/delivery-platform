import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.permissions import RoleCode
from app.core.security import create_ws_ticket
from app.models.enums import DeliveryStatus
from app.websocket.manager import fleet_hub

TICKET_URL = "/api/v1/ws/ticket"
WS_URL = "/api/v1/ws/fleet"
LOCATIONS = "/api/v1/locations"
MISSIONS = "/api/v1/missions"
DRIVER_EMAIL = "driver@example.com"


@pytest.fixture(autouse=True)
def _clean_hub():
    fleet_hub.clear()
    yield
    fleet_hub.clear()


def ago(**delta) -> str:
    return (datetime.now(UTC) - timedelta(**delta)).isoformat()


def point(recorded_at=None, latitude=5.32, longitude=-4.01):
    return {
        "client_event_id": str(uuid.uuid4()),
        "latitude": latitude,
        "longitude": longitude,
        "accuracy_m": 12.0,
        "recorded_at": recorded_at or ago(seconds=1),
    }


def get_ticket(client, headers) -> str:
    response = client.post(TICKET_URL, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["ticket"]


def connect(client, ticket, **options):
    return client.websocket_connect(f"{WS_URL}?ticket={ticket}", **options)


def within(seconds, function):
    """Appelle function avec un délai maximal : un test ne reste jamais bloqué."""
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(function)
    try:
        return future.result(timeout=seconds)
    finally:
        pool.shutdown(wait=False)


def receive_json(websocket, timeout=5):
    return within(timeout, websocket.receive_json)


def receive_mission_broadcast(websocket, notification_type):
    messages = [receive_json(websocket), receive_json(websocket)]
    by_type = {message["type"]: message["data"] for message in messages}
    assert set(by_type) == {"mission", "notification"}
    assert by_type["notification"]["type"] == notification_type
    return {"type": "mission", "data": by_type["mission"]}


def rejection_code(client, ticket, **options) -> int:
    with pytest.raises(WebSocketDisconnect) as error:
        with connect(client, ticket, **options):
            pass
    return error.value.code


def test_ticket_is_reserved_to_staff(client, create_driver, auth_headers, manager_headers):
    create_driver()
    assert client.post(TICKET_URL, headers=auth_headers(DRIVER_EMAIL)).status_code == 403
    assert client.post(TICKET_URL).status_code == 401
    response = client.post(TICKET_URL, headers=manager_headers)
    assert response.status_code == 200
    assert response.json()["expires_in"] == 30
    assert response.json()["ticket"]


def test_ticket_and_access_token_are_not_interchangeable(client, manager_headers):
    ticket = get_ticket(client, manager_headers)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ticket}"}).status_code == 401

    access_token = manager_headers["Authorization"].removeprefix("Bearer ")
    assert rejection_code(client, access_token) == 1008


def test_connection_requires_a_valid_staff_ticket(client, manager_headers, create_driver, monkeypatch):
    driver = create_driver()
    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect(WS_URL):  # aucun ticket
            pass
    assert error.value.code == 1008

    assert rejection_code(client, "garbage") == 1008
    # Ticket valide, mais au nom d'un livreur (ni ADMIN ni MANAGER)
    assert rejection_code(client, create_ws_ticket(str(driver.user_id))) == 1008

    monkeypatch.setattr(get_settings(), "ws_ticket_ttl_seconds", -1)  # ticket déjà expiré
    assert rejection_code(client, get_ticket(client, manager_headers)) == 1008


def test_a_deactivated_user_cannot_connect(client, create_user, auth_headers, db_session):
    user = create_user(email="boss@example.com", role_code=RoleCode.MANAGER)
    ticket = get_ticket(client, auth_headers("boss@example.com"))
    user.is_active = False
    db_session.commit()
    assert rejection_code(client, ticket) == 1008


def test_a_ticket_can_only_be_used_once(client, manager_headers):
    ticket = get_ticket(client, manager_headers)
    with connect(client, ticket) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
    assert rejection_code(client, ticket) == 1008


def test_origin_is_checked_when_an_allowlist_is_configured(client, manager_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "websocket_allowed_origins", ["https://app.example.com"])

    bad = get_ticket(client, manager_headers)
    assert rejection_code(client, bad, headers={"origin": "https://evil.example.com"}) == 1008

    good = get_ticket(client, manager_headers)
    with connect(client, good, headers={"origin": "https://app.example.com"}) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"

    # Client non navigateur : pas d'en-tête Origin, accepté.
    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"


def test_snapshot_is_sent_on_connect(client, manager_headers, create_mission, create_location):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    create_location(
        mission.driver, mission.delivery, latitude=5.31, longitude=-4.01,
        recorded_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    with connect(client, get_ticket(client, manager_headers)) as websocket:
        message = receive_json(websocket)

    assert message["type"] == "snapshot"
    assert message["data"]["stale_after_seconds"] == 120
    [item] = message["data"]["items"]
    assert item["driver_id"] == mission.driver.id
    assert (item["latitude"], item["longitude"]) == (5.31, -4.01)


def test_a_position_is_broadcast_to_connected_staff(client, manager_headers, create_mission, auth_headers):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        response = client.post(
            LOCATIONS,
            json={"points": [point(latitude=5.4, longitude=-3.9)]},
            headers=auth_headers(DRIVER_EMAIL),
        )
        assert response.json()["accepted"] == 1
        message = receive_json(websocket)

    assert message["type"] == "location"
    data = message["data"]
    assert data["driver_id"] == mission.driver.id
    assert data["delivery_reference"] == mission.delivery.reference
    assert (data["latitude"], data["longitude"]) == (5.4, -3.9)
    assert data["is_recent"] is True


def test_old_catch_up_positions_are_not_broadcast(
    client, db_session, manager_headers, create_mission, auth_headers
):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    mission.assignment.started_at = datetime.now(UTC) - timedelta(hours=1)  # mission commencée depuis 1 h
    db_session.commit()
    driver_headers = auth_headers(DRIVER_EMAIL)

    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        old = client.post(
            LOCATIONS,
            json={"points": [point(recorded_at=ago(minutes=10), latitude=1.0)]},
            headers=driver_headers,
        )
        assert old.json()["accepted"] == 1  # enregistrée, mais ancienne : pas diffusée
        client.post(LOCATIONS, json={"points": [point(latitude=5.4)]}, headers=driver_headers)
        message = receive_json(websocket)

    assert message["data"]["latitude"] == 5.4  # le premier message reçu est la position récente


def test_mission_events_are_broadcast(client, manager_headers, create_mission, auth_headers):
    mission = create_mission()  # AFFECTEE
    driver_headers = auth_headers(DRIVER_EMAIL)
    url = f"{MISSIONS}/{mission.delivery.id}"
    expected = {
        "delivery_id": mission.delivery.id,
        "reference": mission.delivery.reference,
        "driver_id": mission.driver.id,
    }

    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        assert client.post(f"{url}/start", headers=driver_headers).status_code == 200
        started = receive_mission_broadcast(websocket, "MISSION_STARTED")

        proof = {"type": "RECIPIENT_NAME", "recipient_name": "Awa Traoré"}
        assert client.post(f"{url}/proofs", json=proof, headers=driver_headers).status_code == 201
        assert client.post(f"{url}/complete", headers=driver_headers).status_code == 200
        completed = receive_mission_broadcast(websocket, "MISSION_COMPLETED")

    assert started == {"type": "mission", "data": {**expected, "status": "EN_COURS"}}
    assert completed == {"type": "mission", "data": {**expected, "status": "LIVREE"}}


def test_a_failed_mission_is_broadcast(client, manager_headers, create_mission, auth_headers):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        response = client.post(
            f"{MISSIONS}/{mission.delivery.id}/fail",
            json={"motif": "Destinataire absent"},
            headers=auth_headers(DRIVER_EMAIL),
        )
        assert response.status_code == 200
        message = receive_mission_broadcast(websocket, "MISSION_FAILED")

    assert message["data"]["status"] == "ECHEC"


def test_ping_gets_a_pong_and_other_messages_are_ignored(client, manager_headers):
    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        websocket.send_text("n'importe quoi")
        websocket.send_bytes(b"\x00\x01")
        websocket.send_text("ping")
        assert within(5, websocket.receive_text) == "pong"


def test_disconnected_clients_are_forgotten(client, manager_headers):
    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        assert fleet_hub.connection_count == 1
    assert fleet_hub.connection_count == 0


def test_connection_limits(client, create_user, auth_headers, manager_headers, monkeypatch):
    # Par utilisateur
    monkeypatch.setattr(get_settings(), "ws_max_connections_per_user", 1)
    first_ticket = get_ticket(client, manager_headers)
    second_ticket = get_ticket(client, manager_headers)
    with connect(client, first_ticket) as first:
        assert receive_json(first)["type"] == "snapshot"
        assert rejection_code(client, second_ticket) == 1013
    # La place est libre après la déconnexion.
    with connect(client, get_ticket(client, manager_headers)) as again:
        assert receive_json(again)["type"] == "snapshot"

    # Au total
    monkeypatch.setattr(get_settings(), "ws_max_connections", 1)
    create_user(email="boss2@example.com", role_code=RoleCode.MANAGER)
    other_headers = auth_headers("boss2@example.com")
    with connect(client, get_ticket(client, manager_headers)) as one:
        assert receive_json(one)["type"] == "snapshot"
        assert rejection_code(client, get_ticket(client, other_headers)) == 1013


def test_connection_is_closed_when_its_lifetime_ends(client, manager_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ws_max_connection_seconds", 1)
    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        with pytest.raises(WebSocketDisconnect) as error:
            receive_json(websocket)
    assert error.value.code == 4000


def test_a_user_deactivated_while_connected_is_disconnected(
    client, create_user, auth_headers, db_session, monkeypatch
):
    monkeypatch.setattr(get_settings(), "ws_revalidate_seconds", 1)
    user = create_user(email="boss@example.com", role_code=RoleCode.MANAGER)
    ticket = get_ticket(client, auth_headers("boss@example.com"))

    with connect(client, ticket) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        user.is_active = False
        db_session.commit()
        with pytest.raises(WebSocketDisconnect) as error:
            receive_json(websocket)
    assert error.value.code == 1008


def test_notifications_are_pushed_to_connected_staff(client, manager_headers, create_mission, auth_headers):
    mission = create_mission()  # AFFECTEE
    with connect(client, get_ticket(client, manager_headers)) as websocket:
        assert receive_json(websocket)["type"] == "snapshot"
        start = client.post(f"{MISSIONS}/{mission.delivery.id}/start", headers=auth_headers(DRIVER_EMAIL))
        assert start.status_code == 200
        messages = [receive_json(websocket), receive_json(websocket)]

    by_type = {message["type"]: message["data"] for message in messages}
    assert set(by_type) == {"mission", "notification"}
    assert by_type["notification"]["type"] == "MISSION_STARTED"
    assert by_type["notification"]["read_at"] is None
    assert mission.delivery.reference in by_type["notification"]["message"]