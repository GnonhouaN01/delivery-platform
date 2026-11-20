import pytest

from app.core.permissions import RoleCode
from app.models.enums import VehicleStatus, VehicleType

VEHICLES = "/api/v1/vehicles"
MANAGER_EMAIL = "manager@example.com"
PAYLOAD = {
    "immatriculation": "1234 ab 01",
    "marque": "Toyota",
    "modele": "Hilux",
    "type": "VAN",
    "capacity_kg": 1000,
}


def manager_headers(create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    return auth_headers(MANAGER_EMAIL)


def test_manager_creates_vehicle(client, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    response = client.post(VEHICLES, json=PAYLOAD, headers=headers)
    assert response.status_code == 201
    body = response.json()
    assert body["immatriculation"] == "1234AB01"
    assert body["type"] == "VAN"
    assert body["status"] == "AVAILABLE"
    assert body["is_active"] is True
    assert body["is_assignable"] is True


def test_duplicate_registration_is_409(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    create_vehicle(immatriculation="1234AB01")
    # "1234 ab 01" se normalise en "1234AB01" : même plaque.
    assert client.post(VEHICLES, json=PAYLOAD, headers=headers).status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        {"immatriculation": "!!!!"},
        {"capacity_kg": 0},
        {"type": "SPACESHIP"},
        {"status": "ASSIGNED"},
        {"marque": "   "},
    ],
)
def test_invalid_payloads_are_422(client, create_user, auth_headers, change):
    headers = manager_headers(create_user, auth_headers)
    response = client.post(VEHICLES, json={**PAYLOAD, **change}, headers=headers)
    assert response.status_code == 422


def test_driver_role_cannot_use_vehicle_endpoints(client, create_user, create_vehicle, auth_headers):
    create_user(email="driver@example.com")
    vehicle = create_vehicle()
    headers = auth_headers("driver@example.com")
    assert client.get(VEHICLES, headers=headers).status_code == 403
    assert client.post(VEHICLES, json=PAYLOAD, headers=headers).status_code == 403
    assert client.get(f"{VEHICLES}/{vehicle.id}", headers=headers).status_code == 403
    assert client.patch(f"{VEHICLES}/{vehicle.id}", json={"marque": "Ford"}, headers=headers).status_code == 403
    assert client.get(VEHICLES).status_code == 401


def test_list_vehicles_filters_and_pagination(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    create_vehicle(immatriculation="1111AA01", marque="Toyota", modele="Hilux",
                   vehicle_type=VehicleType.VAN, capacity_kg=1000)
    create_vehicle(immatriculation="2222BB02", marque="Honda", modele="CB125",
                   vehicle_type=VehicleType.MOTORCYCLE, capacity_kg=50,
                   status=VehicleStatus.MAINTENANCE)
    create_vehicle(immatriculation="3333CC03", marque="Renault", modele="Master",
                   vehicle_type=VehicleType.VAN, capacity_kg=1500,
                   status=VehicleStatus.UNAVAILABLE, is_active=False)

    page = client.get(VEHICLES, params={"limit": 2}, headers=headers).json()
    assert page["total"] == 3
    assert len(page["items"]) == 2

    assert client.get(VEHICLES, params={"type": "VAN"}, headers=headers).json()["total"] == 2
    assert client.get(VEHICLES, params={"status": "MAINTENANCE"}, headers=headers).json()["total"] == 1
    assert client.get(VEHICLES, params={"is_active": "false"}, headers=headers).json()["total"] == 1
    # La recherche tolère les espaces dans la plaque.
    assert client.get(VEHICLES, params={"q": "2222 bb"}, headers=headers).json()["total"] == 1
    assert client.get(VEHICLES, params={"q": "honda"}, headers=headers).json()["total"] == 1

    ordered = client.get(VEHICLES, params={"sort_by": "capacity_kg", "order": "asc"}, headers=headers).json()
    assert ordered["items"][0]["capacity_kg"] == 50

    assert client.get(VEHICLES, params={"limit": 1000}, headers=headers).status_code == 422
    assert client.get(VEHICLES, params={"inconnu": "x"}, headers=headers).status_code == 422


def test_get_unknown_vehicle_is_404(client, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    assert client.get(f"{VEHICLES}/999999", headers=headers).status_code == 404


def test_update_vehicle_fields(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    vehicle = create_vehicle()
    response = client.patch(
        f"{VEHICLES}/{vehicle.id}",
        json={"marque": "Ford", "modele": "Transit", "type": "TRUCK", "capacity_kg": 2000},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["marque"], body["modele"], body["type"], body["capacity_kg"]) == ("Ford", "Transit", "TRUCK", 2000)


def test_update_registration_conflict(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    create_vehicle(immatriculation="1111AA01")
    other = create_vehicle(immatriculation="2222BB02")
    url = f"{VEHICLES}/{other.id}"
    assert client.patch(url, json={"immatriculation": "1111 aa 01"}, headers=headers).status_code == 409
    # Sa propre plaque, écrite autrement, reste acceptée.
    assert client.patch(url, json={"immatriculation": "2222-bb-02"}, headers=headers).status_code == 200


def test_assigned_and_unknown_fields_are_rejected(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    vehicle = create_vehicle()
    url = f"{VEHICLES}/{vehicle.id}"
    assert client.patch(url, json={"status": "ASSIGNED"}, headers=headers).status_code == 422
    assert client.patch(url, json={"id": 5}, headers=headers).status_code == 422


def test_status_and_deactivation_blocked_while_assigned(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    vehicle = create_vehicle(status=VehicleStatus.ASSIGNED)
    url = f"{VEHICLES}/{vehicle.id}"
    assert client.patch(url, json={"status": "MAINTENANCE"}, headers=headers).status_code == 409
    assert client.patch(url, json={"is_active": False}, headers=headers).status_code == 409
    # Les autres champs restent modifiables.
    assert client.patch(url, json={"marque": "Ford"}, headers=headers).status_code == 200


def test_deactivating_makes_vehicle_unavailable_and_not_assignable(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    vehicle = create_vehicle()
    response = client.patch(f"{VEHICLES}/{vehicle.id}", json={"is_active": False}, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["is_active"] is False
    assert body["status"] == "UNAVAILABLE"
    assert body["is_assignable"] is False


def test_inactive_vehicle_cannot_be_made_available(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    vehicle = create_vehicle(status=VehicleStatus.UNAVAILABLE, is_active=False)
    url = f"{VEHICLES}/{vehicle.id}"
    assert client.patch(url, json={"status": "AVAILABLE"}, headers=headers).status_code == 409

    # Réactiver et rendre disponible dans la même requête fonctionne.
    response = client.patch(url, json={"is_active": True, "status": "AVAILABLE"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["is_assignable"] is True

    # Désactiver et rendre disponible dans la même requête est refusé.
    assert client.patch(url, json={"is_active": False, "status": "AVAILABLE"}, headers=headers).status_code == 409


def test_maintenance_cycle(client, create_vehicle, create_user, auth_headers):
    headers = manager_headers(create_user, auth_headers)
    vehicle = create_vehicle()
    url = f"{VEHICLES}/{vehicle.id}"

    maintenance = client.patch(url, json={"status": "MAINTENANCE"}, headers=headers).json()
    assert maintenance["status"] == "MAINTENANCE"
    assert maintenance["is_assignable"] is False

    back = client.patch(url, json={"status": "AVAILABLE"}, headers=headers).json()
    assert back["is_assignable"] is True