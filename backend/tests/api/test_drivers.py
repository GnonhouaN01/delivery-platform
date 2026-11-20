from app.core.permissions import RoleCode
from app.models.enums import DriverAvailability, DriverStatus

DRIVERS = "/api/v1/drivers"
USERS = "/api/v1/users"
ADMIN_EMAIL = "admin@example.com"
MANAGER_EMAIL = "manager@example.com"
DRIVER_EMAIL = "driver@example.com"


def test_manager_creates_driver_profile(client, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    user = create_user(email=DRIVER_EMAIL)
    response = client.post(
        DRIVERS,
        json={"user_id": user.id, "telephone": "+225 01 02 03 04 05"},
        headers=auth_headers(MANAGER_EMAIL),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["telephone"] == "+2250102030405"
    assert body["status"] == "ACTIVE"
    assert body["availability"] == "UNAVAILABLE"
    assert body["is_assignable"] is False
    assert body["user"]["email"] == DRIVER_EMAIL
    assert "password_hash" not in body["user"]


def test_create_driver_rejects_non_driver_account(client, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    other = create_user(email="other.manager@example.com", role_code=RoleCode.MANAGER)
    response = client.post(
        DRIVERS,
        json={"user_id": other.id, "telephone": "+2250102030405"},
        headers=auth_headers(MANAGER_EMAIL),
    )
    assert response.status_code == 422


def test_create_driver_twice_is_409(client, create_driver, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    driver = create_driver()
    response = client.post(
        DRIVERS,
        json={"user_id": driver.user_id, "telephone": "+2250102030405"},
        headers=auth_headers(MANAGER_EMAIL),
    )
    assert response.status_code == 409


def test_create_driver_unknown_user_is_404(client, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    response = client.post(
        DRIVERS,
        json={"user_id": 999999, "telephone": "+2250102030405"},
        headers=auth_headers(MANAGER_EMAIL),
    )
    assert response.status_code == 404


def test_invalid_phone_is_422(client, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    user = create_user(email=DRIVER_EMAIL)
    response = client.post(
        DRIVERS,
        json={"user_id": user.id, "telephone": "pas-un-numero"},
        headers=auth_headers(MANAGER_EMAIL),
    )
    assert response.status_code == 422


def test_driver_role_cannot_use_staff_endpoints(client, create_driver, auth_headers):
    driver = create_driver()
    headers = auth_headers(DRIVER_EMAIL)
    assert client.get(DRIVERS, headers=headers).status_code == 403
    assert client.get(f"{DRIVERS}/{driver.id}", headers=headers).status_code == 403
    assert client.post(DRIVERS, json={"user_id": 1, "telephone": "+2250102030405"}, headers=headers).status_code == 403
    assert client.patch(f"{DRIVERS}/{driver.id}", json={"telephone": "+2250102030405"}, headers=headers).status_code == 403
    assert client.get(DRIVERS).status_code == 401


def test_list_drivers_filters_and_pagination(client, create_driver, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    create_driver(email="driver0@example.com")
    create_driver(email="driver1@example.com")
    create_driver(
        email="driver2@example.com",
        status=DriverStatus.SUSPENDED,
        availability=DriverAvailability.UNAVAILABLE,
    )
    headers = auth_headers(MANAGER_EMAIL)

    page = client.get(DRIVERS, params={"limit": 2}, headers=headers).json()
    assert page["total"] == 3
    assert len(page["items"]) == 2

    available = client.get(DRIVERS, params={"availability": "AVAILABLE"}, headers=headers).json()
    assert available["total"] == 2
    suspended = client.get(DRIVERS, params={"status": "SUSPENDED"}, headers=headers).json()
    assert suspended["total"] == 1
    found = client.get(DRIVERS, params={"q": "driver1"}, headers=headers).json()
    assert found["total"] == 1

    assert client.get(DRIVERS, params={"limit": 1000}, headers=headers).status_code == 422
    assert client.get(DRIVERS, params={"inconnu": "x"}, headers=headers).status_code == 422


def test_get_unknown_driver_is_404(client, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    response = client.get(f"{DRIVERS}/999999", headers=auth_headers(MANAGER_EMAIL))
    assert response.status_code == 404


def test_suspending_an_available_driver_makes_it_unavailable(client, create_driver, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    driver = create_driver()
    response = client.patch(
        f"{DRIVERS}/{driver.id}",
        json={"telephone": "+225 07 08 09 10 11", "status": "SUSPENDED"},
        headers=auth_headers(MANAGER_EMAIL),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["telephone"] == "+2250708091011"
    assert body["status"] == "SUSPENDED"
    assert body["availability"] == "UNAVAILABLE"
    assert body["is_assignable"] is False


def test_busy_and_unknown_fields_are_rejected(client, create_driver, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    driver = create_driver()
    headers = auth_headers(MANAGER_EMAIL)
    url = f"{DRIVERS}/{driver.id}"
    assert client.patch(url, json={"availability": "BUSY"}, headers=headers).status_code == 422
    assert client.patch(url, json={"user_id": 1}, headers=headers).status_code == 422


def test_suspended_driver_cannot_be_made_available(client, create_driver, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    driver = create_driver(status=DriverStatus.SUSPENDED, availability=DriverAvailability.UNAVAILABLE)
    headers = auth_headers(MANAGER_EMAIL)
    url = f"{DRIVERS}/{driver.id}"
    assert client.patch(url, json={"availability": "AVAILABLE"}, headers=headers).status_code == 409

    # Même contrôle quand le statut et la disponibilité changent dans la même requête.
    active = create_driver(email="driver2@example.com")
    response = client.patch(
        f"{DRIVERS}/{active.id}",
        json={"status": "SUSPENDED", "availability": "AVAILABLE"},
        headers=headers,
    )
    assert response.status_code == 409


def test_availability_cannot_change_while_busy(client, create_driver, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    driver = create_driver(availability=DriverAvailability.BUSY)
    response = client.patch(
        f"{DRIVERS}/{driver.id}",
        json={"availability": "UNAVAILABLE"},
        headers=auth_headers(MANAGER_EMAIL),
    )
    assert response.status_code == 409


def test_driver_reads_profile_and_sets_availability(client, create_driver, auth_headers):
    create_driver(availability=DriverAvailability.UNAVAILABLE)
    headers = auth_headers(DRIVER_EMAIL)

    me = client.get(f"{DRIVERS}/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["email"] == DRIVER_EMAIL

    available = client.patch(f"{DRIVERS}/me/availability", json={"availability": "AVAILABLE"}, headers=headers)
    assert available.status_code == 200
    assert available.json()["is_assignable"] is True

    unavailable = client.patch(f"{DRIVERS}/me/availability", json={"availability": "UNAVAILABLE"}, headers=headers)
    assert unavailable.json()["availability"] == "UNAVAILABLE"


def test_driver_self_availability_rules(client, create_driver, auth_headers):
    create_driver(availability=DriverAvailability.BUSY)
    headers = auth_headers(DRIVER_EMAIL)
    url = f"{DRIVERS}/me/availability"
    assert client.patch(url, json={"availability": "UNAVAILABLE"}, headers=headers).status_code == 409
    assert client.patch(url, json={"availability": "BUSY"}, headers=headers).status_code == 422


def test_me_endpoints_errors(client, create_user, auth_headers):
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    create_user(email="noprofile@example.com")  # rôle DRIVER mais sans fiche
    assert client.get(f"{DRIVERS}/me", headers=auth_headers(MANAGER_EMAIL)).status_code == 403
    assert client.get(f"{DRIVERS}/me", headers=auth_headers("noprofile@example.com")).status_code == 404


def test_deactivated_account_makes_driver_not_assignable(client, create_driver, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    create_user(email=MANAGER_EMAIL, role_code=RoleCode.MANAGER)
    driver = create_driver()

    response = client.patch(
        f"{USERS}/{driver.user_id}", json={"is_active": False}, headers=auth_headers(ADMIN_EMAIL)
    )
    assert response.status_code == 200

    body = client.get(f"{DRIVERS}/{driver.id}", headers=auth_headers(MANAGER_EMAIL)).json()
    assert body["user"]["is_active"] is False
    assert body["is_assignable"] is False