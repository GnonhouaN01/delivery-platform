from app.core.config import get_settings
from app.core.rate_limit import limiter
from tests.conftest import TEST_PASSWORD

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"


def login(client, email="driver@example.com", password=TEST_PASSWORD):
    # Formulaire OAuth2 : le champ "username" contient l'e-mail.
    return client.post(LOGIN, data={"username": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_login_success_returns_both_tokens(client, create_user):
    create_user()
    response = login(client)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"] and body["refresh_token"]


def test_login_wrong_password_is_401(client, create_user):
    create_user()
    assert login(client, password="mauvais").status_code == 401


def test_login_unknown_email_gives_same_error(client, create_user):
    create_user()
    wrong = login(client, password="mauvais")
    unknown = login(client, email="inconnu@example.com")
    assert unknown.status_code == 401
    assert unknown.json() == wrong.json()


def test_login_inactive_account_is_403(client, create_user):
    create_user(is_active=False)
    assert login(client).status_code == 403


def test_me_returns_profile_without_password_hash(client, create_user):
    create_user()
    token = login(client).json()["access_token"]
    response = client.get(ME, headers=bearer(token))
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "driver@example.com"
    assert body["role"]["code"] == "DRIVER"
    assert "password_hash" not in body


def test_me_requires_authentication(client):
    assert client.get(ME).status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(client, create_user):
    create_user()
    refresh_token = login(client).json()["refresh_token"]
    assert client.get(ME, headers=bearer(refresh_token)).status_code == 401


def test_deactivated_user_token_is_rejected(client, create_user, db_session):
    user = create_user()
    token = login(client).json()["access_token"]
    user.is_active = False
    db_session.commit()
    assert client.get(ME, headers=bearer(token)).status_code == 403


def test_refresh_rotates_and_detects_reuse(client, create_user):
    create_user()
    first = login(client).json()

    response = client.post(REFRESH, json={"refresh_token": first["refresh_token"]})
    assert response.status_code == 200
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]

    # L'ancien jeton est refusé...
    assert client.post(REFRESH, json={"refresh_token": first["refresh_token"]}).status_code == 401
    # ...et sa réutilisation a révoqué aussi le nouveau.
    assert client.post(REFRESH, json={"refresh_token": second["refresh_token"]}).status_code == 401


def test_logout_revokes_refresh_token(client, create_user):
    create_user()
    refresh_token = login(client).json()["refresh_token"]
    assert client.post(LOGOUT, json={"refresh_token": refresh_token}).status_code == 204
    assert client.post(REFRESH, json={"refresh_token": refresh_token}).status_code == 401


def test_login_is_rate_limited(client, create_user, monkeypatch):
    monkeypatch.setattr(limiter, "enabled", True)
    create_user()
    max_attempts = int(get_settings().login_rate_limit.split("/")[0])
    codes = [login(client, password="mauvais").status_code for _ in range(max_attempts + 1)]
    assert codes[:-1] == [401] * max_attempts
    assert codes[-1] == 429