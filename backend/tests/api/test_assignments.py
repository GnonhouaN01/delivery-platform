import pytest

from app.core.permissions import RoleCode
from app.models.enums import (
    DeliveryStatus,
    DriverAvailability,
    DriverStatus,
    VehicleStatus,
)

DELIVERIES = "/api/v1/deliveries"
DRIVERS = "/api/v1/drivers"
VEHICLES = "/api/v1/vehicles"


def assign(client, headers, delivery, driver, vehicle):
    return client.post(
        f"{DELIVERIES}/{delivery.id}/assign",
        json={"driver_id": driver.id, "vehicle_id": vehicle.id},
        headers=headers,
    )


def get_json(client, headers, url):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_assign_updates_delivery_driver_and_vehicle(
    client, manager_headers, create_delivery, create_driver, create_vehicle
):
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    response = assign(client, manager_headers, delivery, driver, vehicle)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "AFFECTEE"
    assert body["assignment"]["driver"]["id"] == driver.id
    assert body["assignment"]["vehicle"]["id"] == vehicle.id
    assert body["assignment"]["started_at"] is None
    assert body["assignment"]["ended_at"] is None

    busy = get_json(client, manager_headers, f"{DRIVERS}/{driver.id}")
    assert busy["availability"] == "BUSY"
    assert busy["is_assignable"] is False
    assert get_json(client, manager_headers, f"{VEHICLES}/{vehicle.id}")["status"] == "ASSIGNED"

    history = get_json(client, manager_headers, f"{DELIVERIES}/{delivery.id}/history")
    assert [entry["new_status"] for entry in history] == ["EN_ATTENTE", "AFFECTEE"]


@pytest.mark.parametrize(
    "delivery_status",
    [
        DeliveryStatus.AFFECTEE,
        DeliveryStatus.EN_COURS,
        DeliveryStatus.LIVREE,
        DeliveryStatus.ECHEC,
        DeliveryStatus.ANNULEE,
    ],
)
def test_only_a_pending_delivery_can_be_assigned(
    client, manager_headers, create_delivery, create_driver, create_vehicle, delivery_status
):
    delivery = create_delivery(status=delivery_status)
    response = assign(client, manager_headers, delivery, create_driver(), create_vehicle())
    assert response.status_code == 409


def test_unknown_delivery_driver_or_vehicle_is_404(
    client, manager_headers, create_delivery, create_driver, create_vehicle
):
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    url = f"{DELIVERIES}/{delivery.id}/assign"
    ok = {"driver_id": driver.id, "vehicle_id": vehicle.id}

    assert client.post(f"{DELIVERIES}/999999/assign", json=ok, headers=manager_headers).status_code == 404
    assert client.post(url, json={**ok, "driver_id": 999999}, headers=manager_headers).status_code == 404
    assert client.post(url, json={**ok, "vehicle_id": 999999}, headers=manager_headers).status_code == 404


@pytest.mark.parametrize(
    "driver_kwargs",
    [
        {"availability": DriverAvailability.UNAVAILABLE},
        {"availability": DriverAvailability.BUSY},
        {"status": DriverStatus.SUSPENDED, "availability": DriverAvailability.UNAVAILABLE},
        {"is_active": False},
    ],
)
def test_unavailable_driver_is_rejected(
    client, manager_headers, create_delivery, create_driver, create_vehicle, driver_kwargs
):
    delivery, vehicle = create_delivery(), create_vehicle()
    driver = create_driver(**driver_kwargs)
    response = assign(client, manager_headers, delivery, driver, vehicle)
    assert response.status_code == 409
    # Rien n'a changé.
    assert get_json(client, manager_headers, f"{DELIVERIES}/{delivery.id}")["status"] == "EN_ATTENTE"
    assert get_json(client, manager_headers, f"{VEHICLES}/{vehicle.id}")["status"] == "AVAILABLE"


@pytest.mark.parametrize(
    "vehicle_kwargs",
    [
        {"status": VehicleStatus.MAINTENANCE},
        {"status": VehicleStatus.UNAVAILABLE},
        {"status": VehicleStatus.ASSIGNED},
        {"is_active": False, "status": VehicleStatus.UNAVAILABLE},
    ],
)
def test_unavailable_vehicle_is_rejected(
    client, manager_headers, create_delivery, create_driver, create_vehicle, vehicle_kwargs
):
    delivery, driver = create_delivery(), create_driver()
    vehicle = create_vehicle(**vehicle_kwargs)
    response = assign(client, manager_headers, delivery, driver, vehicle)
    assert response.status_code == 409
    assert get_json(client, manager_headers, f"{DELIVERIES}/{delivery.id}")["status"] == "EN_ATTENTE"
    assert get_json(client, manager_headers, f"{DRIVERS}/{driver.id}")["availability"] == "AVAILABLE"


def test_a_resource_cannot_be_assigned_twice(
    client, manager_headers, create_delivery, create_driver, create_vehicle
):
    delivery1, delivery2 = create_delivery(), create_delivery()
    driver1 = create_driver(email="driver1@example.com")
    driver2 = create_driver(email="driver2@example.com")
    vehicle1 = create_vehicle(immatriculation="1111AA01")
    vehicle2 = create_vehicle(immatriculation="2222BB02")

    assert assign(client, manager_headers, delivery1, driver1, vehicle1).status_code == 200
    assert assign(client, manager_headers, delivery2, driver1, vehicle2).status_code == 409  # livreur occupé
    assert assign(client, manager_headers, delivery2, driver2, vehicle1).status_code == 409  # véhicule affecté
    assert assign(client, manager_headers, delivery1, driver2, vehicle2).status_code == 409  # déjà affectée
    assert assign(client, manager_headers, delivery2, driver2, vehicle2).status_code == 200


def test_unassign_releases_resources_and_allows_reassignment(
    client, manager_headers, create_delivery, create_driver, create_vehicle
):
    delivery = create_delivery()
    driver1 = create_driver(email="driver1@example.com")
    driver2 = create_driver(email="driver2@example.com")
    vehicle1 = create_vehicle(immatriculation="1111AA01")
    vehicle2 = create_vehicle(immatriculation="2222BB02")
    unassign_url = f"{DELIVERIES}/{delivery.id}/unassign"
    assert assign(client, manager_headers, delivery, driver1, vehicle1).status_code == 200

    # Sans corps : le motif est facultatif.
    response = client.post(unassign_url, headers=manager_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "EN_ATTENTE"
    assert body["assignment"] is None
    assert get_json(client, manager_headers, f"{DRIVERS}/{driver1.id}")["availability"] == "AVAILABLE"
    assert get_json(client, manager_headers, f"{VEHICLES}/{vehicle1.id}")["status"] == "AVAILABLE"

    # Réaffectation à d'autres ressources, puis nouvelle désaffectation avec motif.
    again = assign(client, manager_headers, delivery, driver2, vehicle2)
    assert again.status_code == 200
    assert again.json()["assignment"]["driver"]["id"] == driver2.id
    assert client.post(unassign_url, json={"motif": "Livreur malade"}, headers=manager_headers).status_code == 200

    history = get_json(client, manager_headers, f"{DELIVERIES}/{delivery.id}/history")
    assert [entry["new_status"] for entry in history] == [
        "EN_ATTENTE", "AFFECTEE", "EN_ATTENTE", "AFFECTEE", "EN_ATTENTE",
    ]
    assert history[-1]["motif"] == "Livreur malade"


def test_unassign_requires_an_assigned_delivery(client, manager_headers, create_delivery):
    delivery = create_delivery()  # EN_ATTENTE
    assert client.post(f"{DELIVERIES}/{delivery.id}/unassign", headers=manager_headers).status_code == 409
    assert client.post(f"{DELIVERIES}/999999/unassign", headers=manager_headers).status_code == 404


def test_cancelling_an_assigned_delivery_releases_resources(
    client, manager_headers, create_delivery, create_driver, create_vehicle
):
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 200

    response = client.post(
        f"{DELIVERIES}/{delivery.id}/cancel", json={"motif": "Commande annulée"}, headers=manager_headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ANNULEE"
    assert response.json()["assignment"] is None
    assert get_json(client, manager_headers, f"{DRIVERS}/{driver.id}")["availability"] == "AVAILABLE"
    assert get_json(client, manager_headers, f"{VEHICLES}/{vehicle.id}")["status"] == "AVAILABLE"

    # L'affectation est terminée sans avoir démarré.
    page = get_json(client, manager_headers, f"{DRIVERS}/{driver.id}/assignments")
    assert page["total"] == 1
    assert page["items"][0]["ended_at"] is not None
    assert page["items"][0]["started_at"] is None


def test_releasing_a_suspended_driver_keeps_him_unavailable(
    client, manager_headers, create_delivery, create_driver, create_vehicle
):
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 200

    suspended = client.patch(f"{DRIVERS}/{driver.id}", json={"status": "SUSPENDED"}, headers=manager_headers)
    assert suspended.status_code == 200
    assert suspended.json()["availability"] == "BUSY"  # occupé tant que la mission n'est pas libérée

    assert client.post(f"{DELIVERIES}/{delivery.id}/unassign", headers=manager_headers).status_code == 200
    freed = get_json(client, manager_headers, f"{DRIVERS}/{driver.id}")
    assert (freed["status"], freed["availability"]) == ("SUSPENDED", "UNAVAILABLE")
    assert get_json(client, manager_headers, f"{VEHICLES}/{vehicle.id}")["status"] == "AVAILABLE"


def test_assignment_endpoints_are_restricted_to_staff(
    client, create_user, create_delivery, create_driver, create_vehicle, auth_headers
):
    create_user(email="plain@example.com")  # rôle DRIVER, sans fiche livreur
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    headers = auth_headers("plain@example.com")

    assert assign(client, headers, delivery, driver, vehicle).status_code == 403
    assert client.post(f"{DELIVERIES}/{delivery.id}/unassign", headers=headers).status_code == 403
    assert client.get(f"{DRIVERS}/{driver.id}/assignments", headers=headers).status_code == 403
    assert client.get(f"{VEHICLES}/{vehicle.id}/assignments", headers=headers).status_code == 403
    assert client.post(f"{DELIVERIES}/{delivery.id}/unassign").status_code == 401


def test_deliveries_can_be_filtered_by_driver_and_vehicle(
    client, manager_headers, create_delivery, create_driver, create_vehicle
):
    delivery1, delivery2 = create_delivery(), create_delivery()
    driver1 = create_driver(email="driver1@example.com")
    driver2 = create_driver(email="driver2@example.com")
    vehicle1 = create_vehicle(immatriculation="1111AA01")
    vehicle2 = create_vehicle(immatriculation="2222BB02")
    assert assign(client, manager_headers, delivery1, driver1, vehicle1).status_code == 200
    assert assign(client, manager_headers, delivery2, driver2, vehicle2).status_code == 200

    def total(**params):
        return client.get(DELIVERIES, params=params, headers=manager_headers).json()["total"]

    assert total(driver_id=driver1.id) == 1
    assert total(vehicle_id=vehicle2.id) == 1
    assert total(driver_id=driver1.id, vehicle_id=vehicle2.id) == 0

    client.post(f"{DELIVERIES}/{delivery1.id}/unassign", headers=manager_headers)
    assert total(driver_id=driver1.id) == 0  # une affectation libérée ne compte plus


def test_assignment_history_endpoints(
    client, manager_headers, create_delivery, create_driver, create_vehicle
):
    delivery, driver, vehicle = create_delivery(), create_driver(), create_vehicle()
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 200
    assert client.post(f"{DELIVERIES}/{delivery.id}/unassign", headers=manager_headers).status_code == 200
    assert assign(client, manager_headers, delivery, driver, vehicle).status_code == 200

    for url in (f"{DRIVERS}/{driver.id}/assignments", f"{VEHICLES}/{vehicle.id}/assignments"):
        page = get_json(client, manager_headers, url)
        assert page["total"] == 2
        assert page["items"][0]["ended_at"] is None  # la plus récente d'abord
        assert page["items"][1]["ended_at"] is not None
        assert page["items"][0]["delivery_id"] == delivery.id

    one = get_json(client, manager_headers, f"{DRIVERS}/{driver.id}/assignments?limit=1")
    assert one["total"] == 2
    assert len(one["items"]) == 1

    assert client.get(f"{DRIVERS}/999999/assignments", headers=manager_headers).status_code == 404
    assert client.get(f"{VEHICLES}/999999/assignments", headers=manager_headers).status_code == 404
    assert client.get(f"{DRIVERS}/{driver.id}/assignments?limit=1000", headers=manager_headers).status_code == 422