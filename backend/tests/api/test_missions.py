from datetime import UTC, datetime

import pytest

from app.core.config import get_settings
from app.models import Assignment
from app.models.enums import DeliveryStatus, DriverAvailability, DriverStatus, VehicleStatus

MISSIONS = "/api/v1/missions"
DELIVERIES = "/api/v1/deliveries"
DRIVERS = "/api/v1/drivers"
VEHICLES = "/api/v1/vehicles"
DRIVER_EMAIL = "driver@example.com"
NAME_PROOF = {"type": "RECIPIENT_NAME", "recipient_name": "Awa Traoré"}


@pytest.fixture
def mission(create_mission):
    return create_mission()  # livraison AFFECTEE du livreur driver@example.com


@pytest.fixture
def headers(mission, auth_headers):
    return auth_headers(DRIVER_EMAIL)


def resources(client, manager_headers, mission):
    driver = client.get(f"{DRIVERS}/{mission.driver.id}", headers=manager_headers).json()
    vehicle = client.get(f"{VEHICLES}/{mission.vehicle.id}", headers=manager_headers).json()
    return driver["availability"], vehicle["status"]


def test_driver_sees_only_his_own_missions(
    client, create_mission, create_driver, create_vehicle, auth_headers
):
    mine = create_mission()
    other = create_mission(
        driver=create_driver(email="other@example.com", availability=DriverAvailability.BUSY),
        vehicle=create_vehicle(immatriculation="9999ZZ99", status=VehicleStatus.ASSIGNED),
    )
    headers = auth_headers(DRIVER_EMAIL)

    page = client.get(MISSIONS, headers=headers).json()
    assert page["total"] == 1
    item = page["items"][0]
    assert item["id"] == mine.delivery.id
    assert item["vehicle"]["immatriculation"] == "1234AB01"
    # Minimisation des données : pas d'e-mail client ni d'identifiants internes.
    assert set(item["customer"]) == {"nom", "telephone"}
    assert "created_by_id" not in item

    assert client.get(f"{MISSIONS}/{mine.delivery.id}", headers=headers).status_code == 200
    # RG-10 : la mission d'un autre livreur est introuvable, comme une mission inexistante.
    assert client.get(f"{MISSIONS}/{other.delivery.id}", headers=headers).status_code == 404
    assert client.get(f"{MISSIONS}/999999", headers=headers).status_code == 404


def test_released_assignment_is_not_a_mission(
    client, db_session, create_driver, create_vehicle, create_delivery, auth_headers
):
    driver, vehicle, delivery = create_driver(), create_vehicle(), create_delivery()
    db_session.add(
        Assignment(
            delivery_id=delivery.id, driver_id=driver.id, vehicle_id=vehicle.id,
            assigned_by_id=delivery.created_by_id, ended_at=datetime.now(UTC),
        )
    )
    db_session.commit()
    headers = auth_headers(DRIVER_EMAIL)
    assert client.get(MISSIONS, headers=headers).json()["total"] == 0
    assert client.get(f"{MISSIONS}/{delivery.id}", headers=headers).status_code == 404


def test_missions_can_be_filtered_by_status(
    client, db_session, create_driver, create_vehicle, create_delivery, auth_headers
):
    driver = create_driver(availability=DriverAvailability.BUSY)
    vehicle1 = create_vehicle(immatriculation="1111AA01")
    vehicle2 = create_vehicle(immatriculation="2222BB02", status=VehicleStatus.ASSIGNED)
    done = create_delivery(status=DeliveryStatus.LIVREE)
    current = create_delivery(status=DeliveryStatus.AFFECTEE)
    now = datetime.now(UTC)
    db_session.add_all(
        [
            Assignment(delivery_id=done.id, driver_id=driver.id, vehicle_id=vehicle1.id,
                       assigned_by_id=done.created_by_id, started_at=now, ended_at=now),
            Assignment(delivery_id=current.id, driver_id=driver.id, vehicle_id=vehicle2.id,
                       assigned_by_id=current.created_by_id),
        ]
    )
    db_session.commit()
    headers = auth_headers(DRIVER_EMAIL)

    def get(**params):
        return client.get(MISSIONS, params=params, headers=headers)

    assert get().json()["total"] == 2
    assert get(status="LIVREE").json()["total"] == 1
    assert get(status="AFFECTEE").json()["total"] == 1
    assert len(get(limit=1).json()["items"]) == 1
    assert get(sort_by="reference").status_code == 422
    assert get(limit=1000).status_code == 422


def test_missions_are_restricted_to_drivers(client, mission, manager_headers):
    url = f"{MISSIONS}/{mission.delivery.id}"
    assert client.get(MISSIONS, headers=manager_headers).status_code == 403
    assert client.post(f"{url}/start", headers=manager_headers).status_code == 403
    assert client.get(MISSIONS).status_code == 401


def test_driver_starts_a_mission(client, mission, headers, manager_headers):
    url = f"{MISSIONS}/{mission.delivery.id}/start"
    response = client.post(url, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "EN_COURS"
    assert body["started_at"] is not None
    assert body["ended_at"] is None

    history = client.get(f"{DELIVERIES}/{mission.delivery.id}/history", headers=manager_headers).json()
    assert history[-1]["old_status"] == "AFFECTEE"
    assert history[-1]["new_status"] == "EN_COURS"
    assert history[-1]["changed_by_id"] == mission.driver.user_id

    # Pendant la mission, le livreur reste occupé et le véhicule affecté.
    assert resources(client, manager_headers, mission) == ("BUSY", "ASSIGNED")
    # Démarrer deux fois est refusé.
    assert client.post(url, headers=headers).status_code == 409


def test_suspended_driver_cannot_start_a_mission(client, create_mission, create_driver, auth_headers):
    suspended = create_driver(status=DriverStatus.SUSPENDED, availability=DriverAvailability.BUSY)
    mission = create_mission(driver=suspended)
    response = client.post(
        f"{MISSIONS}/{mission.delivery.id}/start", headers=auth_headers(DRIVER_EMAIL)
    )
    assert response.status_code == 409


def test_a_driver_cannot_act_on_another_drivers_mission(client, mission, create_driver, auth_headers):
    create_driver(email="other@example.com")
    other = auth_headers("other@example.com")
    url = f"{MISSIONS}/{mission.delivery.id}"

    assert client.post(f"{url}/start", headers=other).status_code == 404
    assert client.post(f"{url}/complete", headers=other).status_code == 404
    assert client.post(f"{url}/fail", json={"motif": "Test motif"}, headers=other).status_code == 404
    assert client.post(f"{url}/proofs", json=NAME_PROOF, headers=other).status_code == 404
    assert client.get(f"{url}/proofs", headers=other).status_code == 404


def test_proof_can_only_be_added_during_the_mission(client, mission, headers):
    response = client.post(f"{MISSIONS}/{mission.delivery.id}/proofs", json=NAME_PROOF, headers=headers)
    assert response.status_code == 409  # AFFECTEE : pas encore démarrée


def test_add_and_list_proofs(client, create_mission, auth_headers, manager_headers):
    started = create_mission(status=DeliveryStatus.EN_COURS)
    headers = auth_headers(DRIVER_EMAIL)
    url = f"{MISSIONS}/{started.delivery.id}/proofs"

    created = client.post(
        url, json={"type": "RECIPIENT_NAME", "recipient_name": "  Awa Traoré "}, headers=headers
    )
    assert created.status_code == 201
    assert created.json()["type"] == "RECIPIENT_NAME"
    assert created.json()["recipient_name"] == "Awa Traoré"

    assert len(client.get(url, headers=headers).json()) == 1
    staff_url = f"{DELIVERIES}/{started.delivery.id}/proofs"
    assert len(client.get(staff_url, headers=manager_headers).json()) == 1
    assert client.get(f"{DELIVERIES}/999999/proofs", headers=manager_headers).status_code == 404
    assert client.get(staff_url, headers=headers).status_code == 403  # route du personnel


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "RECIPIENT_NAME"},
        {"type": "RECIPIENT_NAME", "recipient_name": ""},
        {"type": "RECIPIENT_NAME", "recipient_name": "A"},
        {"type": "PHOTO", "recipient_name": "Awa Traoré"},
        {"type": "SIGNATURE"},
        {"recipient_name": "Awa Traoré"},
        {"type": "RECIPIENT_NAME", "recipient_name": "Awa Traoré", "file_url": "x"},
    ],
)
def test_invalid_proof_payloads_are_422(client, create_mission, auth_headers, payload):
    started = create_mission(status=DeliveryStatus.EN_COURS)
    response = client.post(
        f"{MISSIONS}/{started.delivery.id}/proofs", json=payload, headers=auth_headers(DRIVER_EMAIL)
    )
    assert response.status_code == 422


def test_completion_requires_a_proof_then_releases_resources(
    client, create_mission, auth_headers, manager_headers
):
    started = create_mission(status=DeliveryStatus.EN_COURS)
    headers = auth_headers(DRIVER_EMAIL)
    url = f"{MISSIONS}/{started.delivery.id}"

    # RG-06 : sans preuve, la livraison ne peut pas être clôturée.
    assert client.post(f"{url}/complete", headers=headers).status_code == 422
    assert client.get(url, headers=headers).json()["status"] == "EN_COURS"

    assert client.post(f"{url}/proofs", json=NAME_PROOF, headers=headers).status_code == 201
    done = client.post(f"{url}/complete", headers=headers)
    assert done.status_code == 200
    body = done.json()
    assert body["status"] == "LIVREE"
    assert body["started_at"] is not None
    assert body["ended_at"] is not None

    history = client.get(f"{DELIVERIES}/{started.delivery.id}/history", headers=manager_headers).json()
    assert history[-1]["new_status"] == "LIVREE"
    assert history[-1]["changed_by_id"] == started.driver.user_id
    assert resources(client, manager_headers, started) == ("AVAILABLE", "AVAILABLE")

    # La mission exécutée reste consultable par son livreur.
    assert client.get(url, headers=headers).status_code == 200
    # Plus aucune action possible ensuite.
    assert client.post(f"{url}/complete", headers=headers).status_code == 409
    assert client.post(f"{url}/proofs", json=NAME_PROOF, headers=headers).status_code == 409
    assert client.post(f"{url}/fail", json={"motif": "Trop tard"}, headers=headers).status_code == 409


def test_completion_requires_the_mission_to_be_started(client, mission, headers):
    assert client.post(f"{MISSIONS}/{mission.delivery.id}/complete", headers=headers).status_code == 409


def test_completion_without_proof_when_not_required(client, create_mission, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "proof_required", False)
    started = create_mission(status=DeliveryStatus.EN_COURS)
    response = client.post(
        f"{MISSIONS}/{started.delivery.id}/complete", headers=auth_headers(DRIVER_EMAIL)
    )
    assert response.status_code == 200
    assert response.json()["status"] == "LIVREE"


def test_suspended_driver_can_complete_and_stays_unavailable(
    client, create_mission, create_driver, auth_headers, manager_headers
):
    suspended = create_driver(status=DriverStatus.SUSPENDED, availability=DriverAvailability.BUSY)
    mission = create_mission(driver=suspended, status=DeliveryStatus.EN_COURS)
    headers = auth_headers(DRIVER_EMAIL)
    url = f"{MISSIONS}/{mission.delivery.id}"

    assert client.post(f"{url}/proofs", json=NAME_PROOF, headers=headers).status_code == 201
    assert client.post(f"{url}/complete", headers=headers).status_code == 200
    assert resources(client, manager_headers, mission) == ("UNAVAILABLE", "AVAILABLE")


def test_failure_requires_a_reason_and_releases_resources(
    client, create_mission, auth_headers, manager_headers
):
    started = create_mission(status=DeliveryStatus.EN_COURS)
    headers = auth_headers(DRIVER_EMAIL)
    url = f"{MISSIONS}/{started.delivery.id}"

    for invalid in ({}, {"motif": ""}, {"motif": "  "}, {"motif": "ok"}):
        assert client.post(f"{url}/fail", json=invalid, headers=headers).status_code == 422

    response = client.post(f"{url}/fail", json={"motif": "Destinataire absent"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "ECHEC"
    assert response.json()["ended_at"] is not None

    history = client.get(f"{DELIVERIES}/{started.delivery.id}/history", headers=manager_headers).json()
    assert history[-1]["old_status"] == "EN_COURS"
    assert history[-1]["new_status"] == "ECHEC"
    assert history[-1]["motif"] == "Destinataire absent"
    assert resources(client, manager_headers, started) == ("AVAILABLE", "AVAILABLE")

    # ECHEC est final : aucune autre transition.
    assert client.post(f"{url}/fail", json={"motif": "Encore"}, headers=headers).status_code == 409
    assert client.post(f"{url}/complete", headers=headers).status_code == 409


def test_failure_requires_a_started_mission(client, mission, headers):
    response = client.post(
        f"{MISSIONS}/{mission.delivery.id}/fail", json={"motif": "Test motif"}, headers=headers
    )
    assert response.status_code == 409