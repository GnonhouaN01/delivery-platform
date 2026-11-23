from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.permissions import RoleCode
from app.models import Notification
from app.models.enums import DeliveryStatus, DriverAvailability, NotificationType

NOTIFICATIONS = "/api/v1/notifications"
DELIVERIES = "/api/v1/deliveries"
MISSIONS = "/api/v1/missions"
DRIVER_EMAIL = "driver@example.com"
ADMIN_EMAIL = "admin@example.com"


def inbox(client, headers, **params):
    response = client.get(NOTIFICATIONS, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def types(client, headers):
    return [item["type"] for item in inbox(client, headers)["items"]]


def assign(client, headers, delivery, driver, vehicle):
    return client.post(
        f"{DELIVERIES}/{delivery.id}/assign",
        json={"driver_id": driver.id, "vehicle_id": vehicle.id},
        headers=headers,
    )


# --- Boîte de réception ------------------------------------------------------


def test_a_user_only_sees_his_own_notifications_newest_first(client, create_user, create_notification, auth_headers):
    alice = create_user(email="alice@example.com", role_code=RoleCode.MANAGER)
    bob = create_user(email="bob@example.com")
    now = datetime.now(UTC)
    create_notification(alice, titre="ancienne", created_at=now - timedelta(hours=2))
    create_notification(alice, titre="récente", created_at=now - timedelta(minutes=1))
    create_notification(bob, titre="privée")

    page = inbox(client, auth_headers("alice@example.com"))
    assert [item["titre"] for item in page["items"]] == ["récente", "ancienne"]
    assert (page["total"], page["unread_count"]) == (2, 2)
    assert "user_id" not in page["items"][0]
    assert [item["titre"] for item in inbox(client, auth_headers("bob@example.com"))["items"]] == ["privée"]
    assert client.get(NOTIFICATIONS).status_code == 401


def test_inbox_filters_and_pagination(client, create_user, create_notification, auth_headers):
    user = create_user(email="alice@example.com", role_code=RoleCode.MANAGER)
    create_notification(user, NotificationType.MISSION_STARTED, read=True)
    create_notification(user, NotificationType.MISSION_FAILED)
    create_notification(user, NotificationType.DELIVERY_LATE)
    headers = auth_headers("alice@example.com")

    assert inbox(client, headers)["total"] == 3
    unread = inbox(client, headers, unread_only="true")
    assert (unread["total"], unread["unread_count"]) == (2, 2)
    assert inbox(client, headers, type="MISSION_FAILED")["total"] == 1
    assert len(inbox(client, headers, limit=2)["items"]) == 2

    for params in ({"limit": 1000}, {"inconnu": "x"}, {"type": "AUTRE"}):
        assert client.get(NOTIFICATIONS, params=params, headers=headers).status_code == 422


def test_mark_as_read_is_idempotent_and_private(client, create_user, create_notification, auth_headers):
    alice = create_user(email="alice@example.com", role_code=RoleCode.MANAGER)
    bob = create_user(email="bob@example.com")
    mine, theirs = create_notification(alice), create_notification(bob)
    headers = auth_headers("alice@example.com")

    first = client.patch(f"{NOTIFICATIONS}/{mine.id}/read", headers=headers)
    assert first.status_code == 200
    assert first.json()["read_at"] is not None
    second = client.patch(f"{NOTIFICATIONS}/{mine.id}/read", headers=headers)
    assert second.json()["read_at"] == first.json()["read_at"]  # la première date est conservée
    assert inbox(client, headers)["unread_count"] == 0

    # La notification d'un autre est introuvable (contrôle d'objet), et reste non lue.
    assert client.patch(f"{NOTIFICATIONS}/{theirs.id}/read", headers=headers).status_code == 404
    assert client.patch(f"{NOTIFICATIONS}/999999/read", headers=headers).status_code == 404
    assert inbox(client, auth_headers("bob@example.com"))["unread_count"] == 1
    assert client.patch(f"{NOTIFICATIONS}/{mine.id}/read").status_code == 401


def test_read_all_only_touches_my_notifications(client, create_user, create_notification, auth_headers):
    alice = create_user(email="alice@example.com", role_code=RoleCode.MANAGER)
    bob = create_user(email="bob@example.com")
    for _ in range(2):
        create_notification(alice)
    create_notification(alice, read=True)
    create_notification(bob)
    create_notification(bob)
    alice_headers, bob_headers = auth_headers("alice@example.com"), auth_headers("bob@example.com")

    assert client.post(f"{NOTIFICATIONS}/read-all", headers=alice_headers).json() == {"updated": 2}
    assert inbox(client, alice_headers)["unread_count"] == 0
    assert inbox(client, bob_headers)["unread_count"] == 2
    assert client.post(f"{NOTIFICATIONS}/read-all", headers=alice_headers).json() == {"updated": 0}
    assert client.post(f"{NOTIFICATIONS}/read-all").status_code == 401


# --- Déclencheurs ------------------------------------------------------------


def test_assignment_notifies_the_driver_with_minimal_information(
    client, manager_headers, create_user, create_delivery, create_driver, create_vehicle, auth_headers
):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 200

    page = inbox(client, auth_headers(DRIVER_EMAIL))
    [item] = page["items"]
    assert item["type"] == "MISSION_ASSIGNED"
    assert item["delivery_id"] == delivery.id
    assert item["read_at"] is None
    assert page["unread_count"] == 1
    # Données minimales : la référence seulement, ni nom du client ni adresse.
    assert delivery.reference in item["message"]
    for forbidden in ("Awa", "Traoré", "Riviera", "Yopougon"):
        assert forbidden not in item["titre"] + item["message"]
    # Le personnel n'est pas notifié d'une simple affectation.
    assert types(client, manager_headers) == []
    assert types(client, auth_headers(ADMIN_EMAIL)) == []


def test_a_refused_operation_sends_no_notification(
    client, manager_headers, create_delivery, create_driver, create_vehicle, auth_headers
):
    delivery, vehicle = create_delivery(), create_vehicle()
    driver = create_driver(availability=DriverAvailability.UNAVAILABLE)  # non affectable : 409
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 409
    assert types(client, auth_headers(DRIVER_EMAIL)) == []


def test_modifying_an_assigned_delivery_notifies_the_driver(
    client, manager_headers, create_delivery, create_driver, create_vehicle, auth_headers
):
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 200
    driver_headers = auth_headers(DRIVER_EMAIL)

    response = client.patch(
        f"{DELIVERIES}/{delivery.id}", json={"consignes": "Appeler en arrivant"}, headers=manager_headers
    )
    assert response.status_code == 200
    assert types(client, driver_headers) == ["MISSION_UPDATED", "MISSION_ASSIGNED"]

    # Une livraison non affectée n'a personne à prévenir.
    other = create_delivery()
    assert client.patch(f"{DELIVERIES}/{other.id}", json={"consignes": "X"}, headers=manager_headers).status_code == 200
    assert types(client, driver_headers) == ["MISSION_UPDATED", "MISSION_ASSIGNED"]


def test_unassigning_notifies_the_previous_driver(
    client, manager_headers, create_delivery, create_driver, create_vehicle, auth_headers
):
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 200
    assert client.post(f"{DELIVERIES}/{delivery.id}/unassign", headers=manager_headers).status_code == 200
    assert types(client, auth_headers(DRIVER_EMAIL)) == ["MISSION_UNASSIGNED", "MISSION_ASSIGNED"]


def test_cancelling_notifies_the_driver_and_other_staff_but_not_the_actor(
    client, manager_headers, create_user, create_delivery, create_driver, create_vehicle, auth_headers
):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 200

    cancel = client.post(
        f"{DELIVERIES}/{delivery.id}/cancel", json={"motif": "Commande annulée"}, headers=manager_headers
    )
    assert cancel.status_code == 200
    assert types(client, auth_headers(DRIVER_EMAIL)) == ["MISSION_CANCELLED", "MISSION_ASSIGNED"]
    assert types(client, auth_headers(ADMIN_EMAIL)) == ["DELIVERY_CANCELLED"]
    assert types(client, manager_headers) == []  # l'auteur de l'annulation n'est pas notifié


def test_cancelling_an_unassigned_delivery_only_notifies_staff(
    client, manager_headers, create_user, create_delivery, create_driver, auth_headers
):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    create_driver()
    delivery = create_delivery()
    cancel = client.post(
        f"{DELIVERIES}/{delivery.id}/cancel", json={"motif": "Doublon"}, headers=manager_headers
    )
    assert cancel.status_code == 200
    assert types(client, auth_headers(DRIVER_EMAIL)) == []
    assert types(client, auth_headers(ADMIN_EMAIL)) == ["DELIVERY_CANCELLED"]


def test_mission_events_notify_all_staff_but_not_the_driver(
    client, manager_headers, create_user, create_mission, auth_headers
):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    mission = create_mission()  # AFFECTEE
    driver_headers = auth_headers(DRIVER_EMAIL)
    url = f"{MISSIONS}/{mission.delivery.id}"

    assert client.post(f"{url}/start", headers=driver_headers).status_code == 200
    proof = {"type": "RECIPIENT_NAME", "recipient_name": "Awa Traoré"}
    assert client.post(f"{url}/proofs", json=proof, headers=driver_headers).status_code == 201
    assert client.post(f"{url}/complete", headers=driver_headers).status_code == 200

    for headers in (manager_headers, auth_headers(ADMIN_EMAIL)):
        assert types(client, headers) == ["MISSION_COMPLETED", "MISSION_STARTED"]
    assert types(client, driver_headers) == []  # le livreur n'est pas notifié de ses propres actions


def test_a_failed_mission_notifies_staff(client, manager_headers, create_mission, auth_headers):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    response = client.post(
        f"{MISSIONS}/{mission.delivery.id}/fail",
        json={"motif": "Destinataire absent"},
        headers=auth_headers(DRIVER_EMAIL),
    )
    assert response.status_code == 200
    assert types(client, manager_headers) == ["MISSION_FAILED"]


def test_inactive_staff_are_not_notified(
    client, db_session, create_user, create_mission, auth_headers
):
    inactive = create_user(email="old@example.com", role_code=RoleCode.MANAGER, is_active=False)
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    response = client.post(
        f"{MISSIONS}/{mission.delivery.id}/fail",
        json={"motif": "Destinataire absent"},
        headers=auth_headers(DRIVER_EMAIL),
    )
    assert response.status_code == 200
    count = db_session.scalar(
        select(func.count()).select_from(Notification).where(Notification.user_id == inactive.id)
    )
    assert count == 0