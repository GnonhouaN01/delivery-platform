import pytest

CUSTOMERS = "/api/v1/customers"


def test_manager_creates_customer(client, manager_headers):
    response = client.post(
        CUSTOMERS,
        json={
            "nom": "  Awa Traoré ",
            "telephone": "+225 01 02 03 04 05",
            "email": "Awa.Traore@Example.com",
        },
        headers=manager_headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["nom"] == "Awa Traoré"
    assert body["telephone"] == "+2250102030405"
    assert body["email"] == "awa.traore@example.com"
    assert body["is_active"] is True


def test_email_is_optional(client, manager_headers):
    response = client.post(
        CUSTOMERS, json={"nom": "Koffi Yao", "telephone": "0102030405"}, headers=manager_headers
    )
    assert response.status_code == 201
    assert response.json()["email"] is None


@pytest.mark.parametrize(
    "change",
    [{"nom": "A"}, {"telephone": "abc"}, {"email": "pas-un-email"}, {"inconnu": 1}],
)
def test_invalid_customer_payloads_are_422(client, manager_headers, change):
    payload = {"nom": "Awa Traoré", "telephone": "+2250102030405", **change}
    assert client.post(CUSTOMERS, json=payload, headers=manager_headers).status_code == 422


def test_personal_data_is_restricted_to_staff(client, create_user, create_customer, auth_headers):
    create_user(email="driver@example.com")
    customer = create_customer()
    headers = auth_headers("driver@example.com")
    payload = {"nom": "Autre Client", "telephone": "+2250102030405"}

    assert client.get(CUSTOMERS, headers=headers).status_code == 403
    assert client.get(f"{CUSTOMERS}/{customer.id}", headers=headers).status_code == 403
    assert client.post(CUSTOMERS, json=payload, headers=headers).status_code == 403
    assert client.patch(f"{CUSTOMERS}/{customer.id}", json={"nom": "Nouveau"}, headers=headers).status_code == 403
    assert client.get(CUSTOMERS).status_code == 401


def test_list_customers_filters_search_and_pagination(client, create_customer, manager_headers):
    create_customer(nom="Awa Traoré", telephone="+2250102030405")
    create_customer(nom="Koffi Yao", telephone="+2250708091011", email="koffi@example.com")
    create_customer(nom="Marie Kouadio", telephone="+2250505050505", is_active=False)

    page = client.get(CUSTOMERS, params={"limit": 2}, headers=manager_headers).json()
    assert page["total"] == 3
    assert len(page["items"]) == 2

    inactive = client.get(CUSTOMERS, params={"is_active": "false"}, headers=manager_headers).json()
    assert inactive["total"] == 1
    assert client.get(CUSTOMERS, params={"q": "koffi"}, headers=manager_headers).json()["total"] == 1
    # La recherche tolère les espaces dans le numéro.
    assert client.get(CUSTOMERS, params={"q": "07 08"}, headers=manager_headers).json()["total"] == 1

    assert client.get(CUSTOMERS, params={"limit": 1000}, headers=manager_headers).status_code == 422
    assert client.get(CUSTOMERS, params={"inconnu": "x"}, headers=manager_headers).status_code == 422


def test_get_unknown_customer_is_404(client, manager_headers):
    assert client.get(f"{CUSTOMERS}/999999", headers=manager_headers).status_code == 404


def test_update_customer_and_null_semantics(client, create_customer, manager_headers):
    customer = create_customer(email="ancien@example.com")
    url = f"{CUSTOMERS}/{customer.id}"

    response = client.patch(
        url, json={"nom": "Nouveau Nom", "telephone": "07 08 09 10 11"}, headers=manager_headers
    )
    assert response.status_code == 200
    assert response.json()["nom"] == "Nouveau Nom"
    assert response.json()["telephone"] == "0708091011"

    # null efface un champ optionnel.
    cleared = client.patch(url, json={"email": None}, headers=manager_headers)
    assert cleared.status_code == 200
    assert cleared.json()["email"] is None

    # null est refusé sur les champs obligatoires.
    for field in ("nom", "telephone", "is_active"):
        assert client.patch(url, json={field: None}, headers=manager_headers).status_code == 422
    assert client.patch(url, json={"id": 5}, headers=manager_headers).status_code == 422

    # Un corps vide ne change rien.
    unchanged = client.patch(url, json={}, headers=manager_headers)
    assert unchanged.status_code == 200
    assert unchanged.json()["nom"] == "Nouveau Nom"


def test_customer_can_be_archived(client, create_customer, manager_headers):
    customer = create_customer()
    response = client.patch(
        f"{CUSTOMERS}/{customer.id}", json={"is_active": False}, headers=manager_headers
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False