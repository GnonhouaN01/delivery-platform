from app.core.permissions import RoleCode
from tests.conftest import TEST_PASSWORD, login

USERS = "/api/v1/users"
ME = "/api/v1/auth/me"
REFRESH = "/api/v1/auth/refresh"
NEW_PASSWORD = "Nouveau-Mot-De-Passe-34"
ADMIN_EMAIL = "admin@example.com"
DRIVER_EMAIL = "driver@example.com"


def test_admin_creates_user(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    response = client.post(
        USERS,
        json={
            "nom": "Jean Kouassi",
            "email": "Jean.Kouassi@Example.com",
            "password": NEW_PASSWORD,
            "role": "MANAGER",
        },
        headers=auth_headers(ADMIN_EMAIL),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "jean.kouassi@example.com"
    assert body["role"]["code"] == "MANAGER"
    assert body["is_active"] is True
    assert "password" not in body and "password_hash" not in body
    assert login(client, "jean.kouassi@example.com", NEW_PASSWORD).status_code == 200


def test_non_admin_is_forbidden(client, create_user, auth_headers):
    driver = create_user(email=DRIVER_EMAIL)
    headers = auth_headers(DRIVER_EMAIL)
    payload = {"nom": "Autre", "email": "autre@example.com", "password": NEW_PASSWORD, "role": "DRIVER"}

    assert client.get(USERS, headers=headers).status_code == 403
    assert client.post(USERS, json=payload, headers=headers).status_code == 403
    assert client.get(f"{USERS}/{driver.id}", headers=headers).status_code == 403
    assert client.patch(f"{USERS}/{driver.id}", json={"nom": "X Y"}, headers=headers).status_code == 403
    reset = client.post(
        f"{USERS}/{driver.id}/reset-password", json={"new_password": NEW_PASSWORD}, headers=headers
    )
    assert reset.status_code == 403


def test_users_endpoints_require_authentication(client):
    assert client.get(USERS).status_code == 401


def test_duplicate_email_is_409(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    create_user(email=DRIVER_EMAIL)
    response = client.post(
        USERS,
        json={"nom": "Doublon", "email": "DRIVER@example.com", "password": NEW_PASSWORD, "role": "DRIVER"},
        headers=auth_headers(ADMIN_EMAIL),
    )
    assert response.status_code == 409


def test_short_password_is_422(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    response = client.post(
        USERS,
        json={"nom": "Court", "email": "court@example.com", "password": "court", "role": "DRIVER"},
        headers=auth_headers(ADMIN_EMAIL),
    )
    assert response.status_code == 422


def test_list_users_pagination_and_filters(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    for i in range(3):
        create_user(email=f"driver{i}@example.com")
    create_user(email="manager@example.com", role_code=RoleCode.MANAGER)
    headers = auth_headers(ADMIN_EMAIL)

    page = client.get(USERS, params={"limit": 2, "sort_by": "email", "order": "asc"}, headers=headers).json()
    assert page["total"] == 5
    assert len(page["items"]) == 2
    assert page["limit"] == 2

    drivers = client.get(USERS, params={"role": "DRIVER"}, headers=headers).json()
    assert drivers["total"] == 3

    found = client.get(USERS, params={"q": "manager"}, headers=headers).json()
    assert found["total"] == 1

    assert client.get(USERS, params={"limit": 1000}, headers=headers).status_code == 422
    assert client.get(USERS, params={"inconnu": "x"}, headers=headers).status_code == 422


def test_get_unknown_user_is_404(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    response = client.get(f"{USERS}/999999", headers=auth_headers(ADMIN_EMAIL))
    assert response.status_code == 404


def test_update_user_and_reject_unknown_fields(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    driver = create_user(email=DRIVER_EMAIL)
    headers = auth_headers(ADMIN_EMAIL)

    response = client.patch(
        f"{USERS}/{driver.id}", json={"nom": "Nouveau Nom", "role": "MANAGER"}, headers=headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["nom"] == "Nouveau Nom"
    assert body["role"]["code"] == "MANAGER"

    # Un mot de passe ne se change jamais via PATCH.
    response = client.patch(f"{USERS}/{driver.id}", json={"password_hash": "x"}, headers=headers)
    assert response.status_code == 422


def test_cannot_remove_last_active_admin(client, create_user, auth_headers):
    admin = create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    headers = auth_headers(ADMIN_EMAIL)
    url = f"{USERS}/{admin.id}"

    assert client.patch(url, json={"is_active": False}, headers=headers).status_code == 409
    assert client.patch(url, json={"role": "DRIVER"}, headers=headers).status_code == 409


def test_can_demote_admin_when_another_remains(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    other = create_user(email="admin2@example.com", role_code=RoleCode.ADMIN)
    response = client.patch(
        f"{USERS}/{other.id}", json={"role": "DRIVER"}, headers=auth_headers(ADMIN_EMAIL)
    )
    assert response.status_code == 200
    assert response.json()["role"]["code"] == "DRIVER"


def test_deactivated_user_loses_access_immediately(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    driver = create_user(email=DRIVER_EMAIL)
    tokens = login(client, DRIVER_EMAIL).json()
    driver_headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    response = client.patch(
        f"{USERS}/{driver.id}", json={"is_active": False}, headers=auth_headers(ADMIN_EMAIL)
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    assert client.get(ME, headers=driver_headers).status_code == 403
    assert login(client, DRIVER_EMAIL).status_code == 403
    assert client.post(REFRESH, json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_admin_reset_password_revokes_sessions(client, create_user, auth_headers):
    create_user(email=ADMIN_EMAIL, role_code=RoleCode.ADMIN)
    driver = create_user(email=DRIVER_EMAIL)
    tokens = login(client, DRIVER_EMAIL).json()

    response = client.post(
        f"{USERS}/{driver.id}/reset-password",
        json={"new_password": NEW_PASSWORD},
        headers=auth_headers(ADMIN_EMAIL),
    )
    assert response.status_code == 204

    assert login(client, DRIVER_EMAIL).status_code == 401  # ancien mot de passe
    assert login(client, DRIVER_EMAIL, NEW_PASSWORD).status_code == 200
    assert client.post(REFRESH, json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_change_own_password(client, create_user, auth_headers):
    create_user(email=DRIVER_EMAIL)
    headers = auth_headers(DRIVER_EMAIL)
    url = f"{USERS}/me/change-password"

    wrong = client.post(
        url, json={"current_password": "mauvais", "new_password": NEW_PASSWORD}, headers=headers
    )
    assert wrong.status_code == 400

    ok = client.post(
        url, json={"current_password": TEST_PASSWORD, "new_password": NEW_PASSWORD}, headers=headers
    )
    assert ok.status_code == 204
    assert login(client, DRIVER_EMAIL).status_code == 401
    assert login(client, DRIVER_EMAIL, NEW_PASSWORD).status_code == 200