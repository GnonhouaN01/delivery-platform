import pytest

ADDRESSES = "/api/v1/addresses"


def test_create_organization_address_with_coordinates(client, manager_headers):
    response = client.post(
        ADDRESSES,
        json={
            "libelle": "Dépôt Yopougon",
            "adresse": "Zone industrielle, Yopougon",
            "latitude": 5.3364,
            "longitude": -4.0875,
        },
        headers=manager_headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["customer_id"] is None
    assert body["has_coordinates"] is True
    assert body["latitude"] == 5.3364
    assert body["longitude"] == -4.0875
    assert body["is_active"] is True


def test_customer_address_and_ownership_rules(client, create_customer, manager_headers):
    customer = create_customer()
    payload = {"libelle": "Domicile", "adresse": "Cocody, Angré 8e tranche"}

    created = client.post(
        ADDRESSES, json={**payload, "customer_id": customer.id}, headers=manager_headers
    )
    assert created.status_code == 201
    assert created.json()["customer_id"] == customer.id
    assert created.json()["has_coordinates"] is False

    unknown = client.post(ADDRESSES, json={**payload, "customer_id": 999999}, headers=manager_headers)
    assert unknown.status_code == 404

    archived = create_customer(nom="Ancien Client", is_active=False)
    refused = client.post(ADDRESSES, json={**payload, "customer_id": archived.id}, headers=manager_headers)
    assert refused.status_code == 409


@pytest.mark.parametrize(
    "coordinates",
    [
        {"latitude": 91, "longitude": 0},
        {"latitude": 0, "longitude": 181},
        {"latitude": 5.3},
        {"longitude": -4.0},
    ],
)
def test_invalid_coordinates_are_422(client, manager_headers, coordinates):
    payload = {"libelle": "Test", "adresse": "Adresse de test", **coordinates}
    assert client.post(ADDRESSES, json=payload, headers=manager_headers).status_code == 422


def test_addresses_are_restricted_to_staff(client, create_user, create_address, auth_headers):
    create_user(email="driver@example.com")
    address = create_address()
    headers = auth_headers("driver@example.com")
    payload = {"libelle": "Test", "adresse": "Adresse de test"}

    assert client.get(ADDRESSES, headers=headers).status_code == 403
    assert client.get(f"{ADDRESSES}/{address.id}", headers=headers).status_code == 403
    assert client.post(ADDRESSES, json=payload, headers=headers).status_code == 403
    assert client.patch(f"{ADDRESSES}/{address.id}", json={"libelle": "Autre"}, headers=headers).status_code == 403
    assert client.get(ADDRESSES).status_code == 401


def test_list_addresses_filters(client, create_customer, create_address, manager_headers):
    customer = create_customer()
    create_address(customer_id=customer.id, libelle="Domicile", adresse="Cocody Riviera 2",
                   latitude=5.35, longitude=-3.98)
    create_address(customer_id=customer.id, libelle="Bureau", adresse="Plateau, avenue Franchet d'Esperey")
    create_address(libelle="Dépôt Nord", adresse="Abobo, gare routière", is_active=False)

    def total(**params):
        return client.get(ADDRESSES, params=params, headers=manager_headers).json()["total"]

    assert total() == 3
    assert total(customer_id=customer.id) == 2
    assert total(has_coordinates="true") == 1
    assert total(has_coordinates="false") == 2
    assert total(is_active="false") == 1
    assert total(q="riviera") == 1

    assert client.get(ADDRESSES, params={"limit": 1000}, headers=manager_headers).status_code == 422
    assert client.get(ADDRESSES, params={"inconnu": "x"}, headers=manager_headers).status_code == 422


def test_get_unknown_address_is_404(client, manager_headers):
    assert client.get(f"{ADDRESSES}/999999", headers=manager_headers).status_code == 404


def test_update_address_and_coordinates_rules(client, create_address, manager_headers):
    address = create_address(latitude=5.35, longitude=-3.98)
    url = f"{ADDRESSES}/{address.id}"

    renamed = client.patch(
        url, json={"libelle": "Maison", "adresse": "Cocody, Angré 8e tranche"}, headers=manager_headers
    )
    assert renamed.status_code == 200
    assert renamed.json()["libelle"] == "Maison"
    assert renamed.json()["latitude"] == 5.35  # inchangé

    moved = client.patch(url, json={"latitude": 5.36, "longitude": -3.99}, headers=manager_headers)
    assert moved.json()["latitude"] == 5.36
    assert moved.json()["longitude"] == -3.99

    cleared = client.patch(url, json={"latitude": None, "longitude": None}, headers=manager_headers)
    assert cleared.status_code == 200
    assert cleared.json()["latitude"] is None
    assert cleared.json()["has_coordinates"] is False

    # Une seule des deux coordonnées, ou un couple incohérent : refusé.
    assert client.patch(url, json={"latitude": 5.36}, headers=manager_headers).status_code == 422
    assert client.patch(url, json={"latitude": 5.36, "longitude": None}, headers=manager_headers).status_code == 422
    # Le propriétaire ne change pas, et null est interdit sur les champs obligatoires.
    assert client.patch(url, json={"customer_id": 1}, headers=manager_headers).status_code == 422
    assert client.patch(url, json={"adresse": None}, headers=manager_headers).status_code == 422


def test_address_can_be_archived(client, create_address, manager_headers):
    address = create_address()
    response = client.patch(
        f"{ADDRESSES}/{address.id}", json={"is_active": False}, headers=manager_headers
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False