import logging
from datetime import UTC, datetime

import pytest

from app.models.enums import DeliveryStatus

DELIVERIES = "/api/v1/deliveries"


@pytest.fixture
def payload(create_customer, create_address):
    customer = create_customer()
    pickup = create_address(libelle="Dépôt", adresse="Zone industrielle de Yopougon")
    destination = create_address(
        customer_id=customer.id, libelle="Domicile", adresse="Cocody, Riviera 2"
    )
    return {
        "customer_id": customer.id,
        "pickup_address_id": pickup.id,
        "destination_address_id": destination.id,
        "date_souhaitee": "2030-01-15T10:00:00Z",
        "consignes": "Sonner deux fois",
    }


def test_manager_creates_delivery(client, manager_headers, payload, caplog):
    caplog.set_level(logging.INFO, logger="app.services.delivery_service")
    response = client.post(DELIVERIES, json=payload, headers=manager_headers)
    assert response.status_code == 201
    body = response.json()
    assert body["reference"] == f"LIV-{body['id']:06d}"
    assert body["status"] == "EN_ATTENTE"
    assert body["customer"]["id"] == payload["customer_id"]
    assert body["pickup_address"]["libelle"] == "Dépôt"
    assert body["destination_address"]["libelle"] == "Domicile"
    assert body["consignes"] == "Sonner deux fois"
    assert any(
        record.name == "app.services.delivery_service"
        and record.msg == "delivery_created actor_id=%s delivery_id=%s"
        and record.args[1] == body["id"]
        for record in caplog.records
    )

    history = client.get(f"{DELIVERIES}/{body['id']}/history", headers=manager_headers).json()
    assert len(history) == 1
    assert history[0]["old_status"] is None
    assert history[0]["new_status"] == "EN_ATTENTE"


def test_each_delivery_gets_a_unique_reference(client, manager_headers, payload):
    references = {
        client.post(DELIVERIES, json=payload, headers=manager_headers).json()["reference"]
        for _ in range(3)
    }
    assert len(references) == 3


def test_same_pickup_and_destination_is_422(client, manager_headers, payload):
    payload["destination_address_id"] = payload["pickup_address_id"]
    assert client.post(DELIVERIES, json=payload, headers=manager_headers).status_code == 422


def test_date_without_timezone_is_422(client, manager_headers, payload):
    payload["date_souhaitee"] = "2030-01-15T10:00:00"
    assert client.post(DELIVERIES, json=payload, headers=manager_headers).status_code == 422


def test_status_cannot_be_set_at_creation(client, manager_headers, payload):
    payload["status"] = "LIVREE"
    assert client.post(DELIVERIES, json=payload, headers=manager_headers).status_code == 422


def test_unknown_or_archived_references_are_rejected(
    client, manager_headers, payload, create_customer, create_address
):
    def post(**change):
        return client.post(DELIVERIES, json={**payload, **change}, headers=manager_headers)

    assert post(customer_id=999999).status_code == 404
    assert post(pickup_address_id=999999).status_code == 404
    assert post(destination_address_id=999999).status_code == 404

    archived_customer = create_customer(nom="Ancien Client", is_active=False)
    assert post(customer_id=archived_customer.id).status_code == 409

    archived_address = create_address(libelle="Archivée", adresse="Ancienne adresse", is_active=False)
    assert post(destination_address_id=archived_address.id).status_code == 409
    assert post(pickup_address_id=archived_address.id).status_code == 409


def test_deliveries_are_restricted_to_staff(client, create_user, create_delivery, auth_headers, payload):
    create_user(email="driver@example.com")
    delivery = create_delivery()
    headers = auth_headers("driver@example.com")
    url = f"{DELIVERIES}/{delivery.id}"

    assert client.get(DELIVERIES, headers=headers).status_code == 403
    assert client.post(DELIVERIES, json=payload, headers=headers).status_code == 403
    assert client.get(url, headers=headers).status_code == 403
    assert client.patch(url, json={"consignes": "x"}, headers=headers).status_code == 403
    assert client.post(f"{url}/cancel", json={"motif": "Test motif"}, headers=headers).status_code == 403
    assert client.get(f"{url}/history", headers=headers).status_code == 403
    assert client.get(DELIVERIES).status_code == 401


def test_list_deliveries_filters_and_pagination(client, manager_headers, create_customer, create_delivery):
    awa = create_customer(nom="Awa Traoré")
    koffi = create_customer(nom="Koffi Yao")
    first = create_delivery(customer=awa, date_souhaitee=datetime(2030, 1, 10, tzinfo=UTC))
    create_delivery(customer=koffi, status=DeliveryStatus.AFFECTEE,
                    date_souhaitee=datetime(2030, 2, 10, tzinfo=UTC))
    create_delivery(customer=koffi, status=DeliveryStatus.ANNULEE,
                    date_souhaitee=datetime(2030, 3, 10, tzinfo=UTC))

    def get(**params):
        return client.get(DELIVERIES, params=params, headers=manager_headers)

    def total(**params):
        return get(**params).json()["total"]

    assert total() == 3
    assert total(status="AFFECTEE") == 1
    assert total(customer_id=koffi.id) == 2
    assert total(date_from="2030-02-01T00:00:00Z") == 2
    assert total(date_from="2030-02-01T00:00:00Z", date_to="2030-02-28T00:00:00Z") == 1
    assert total(q="koffi") == 2
    assert total(q=first.reference) == 1
    assert len(get(limit=2).json()["items"]) == 2

    ordered = get(sort_by="date_souhaitee", order="asc").json()["items"]
    assert ordered[0]["reference"] == first.reference

    # Paramètres invalides
    assert get(date_from="2030-03-01T00:00:00Z", date_to="2030-01-01T00:00:00Z").status_code == 422
    assert get(date_from="2030-03-01T00:00:00").status_code == 422  # sans fuseau
    assert get(limit=1000).status_code == 422
    assert get(inconnu="x").status_code == 422


def test_get_delivery_and_unknown_delivery(client, manager_headers, create_delivery):
    delivery = create_delivery()
    found = client.get(f"{DELIVERIES}/{delivery.id}", headers=manager_headers)
    assert found.status_code == 200
    assert found.json()["id"] == delivery.id
    assert client.get(f"{DELIVERIES}/999999", headers=manager_headers).status_code == 404


def test_update_delivery_and_null_semantics(client, manager_headers, create_delivery, create_address):
    delivery = create_delivery(consignes="Ancienne consigne")
    new_destination = create_address(libelle="Bureau", adresse="Plateau, avenue Franchet d'Esperey")
    url = f"{DELIVERIES}/{delivery.id}"

    response = client.patch(
        url,
        json={"date_souhaitee": "2030-05-01T08:30:00Z", "destination_address_id": new_destination.id},
        headers=manager_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["destination_address"]["libelle"] == "Bureau"
    assert body["consignes"] == "Ancienne consigne"  # inchangé

    # null efface les consignes
    cleared = client.patch(url, json={"consignes": None}, headers=manager_headers)
    assert cleared.status_code == 200
    assert cleared.json()["consignes"] is None

    # null interdit sur les champs obligatoires
    for field in ("customer_id", "pickup_address_id", "destination_address_id", "date_souhaitee"):
        assert client.patch(url, json={field: None}, headers=manager_headers).status_code == 422

    # Le statut ne se modifie pas ici.
    assert client.patch(url, json={"status": "LIVREE"}, headers=manager_headers).status_code == 422

    # Même adresse de départ et de destination (après fusion avec l'existant)
    same = client.patch(url, json={"pickup_address_id": new_destination.id}, headers=manager_headers)
    assert same.status_code == 422

    # Un corps vide ne change rien.
    assert client.patch(url, json={}, headers=manager_headers).status_code == 200


def test_assigned_delivery_can_still_be_modified(client, manager_headers, create_delivery):
    delivery = create_delivery(status=DeliveryStatus.AFFECTEE)
    response = client.patch(
        f"{DELIVERIES}/{delivery.id}", json={"consignes": "Nouvelle consigne"}, headers=manager_headers
    )
    assert response.status_code == 200


@pytest.mark.parametrize(
    "status",
    [DeliveryStatus.EN_COURS, DeliveryStatus.LIVREE, DeliveryStatus.ECHEC, DeliveryStatus.ANNULEE],
)
def test_delivery_cannot_be_modified_once_started_or_closed(client, manager_headers, create_delivery, status):
    delivery = create_delivery(status=status)
    response = client.patch(
        f"{DELIVERIES}/{delivery.id}", json={"consignes": "Nouvelle consigne"}, headers=manager_headers
    )
    assert response.status_code == 409


def test_cancel_requires_reason_and_records_history(client, manager_headers, create_delivery):
    delivery = create_delivery()
    url = f"{DELIVERIES}/{delivery.id}/cancel"

    for invalid in ({}, {"motif": ""}, {"motif": "   "}, {"motif": "ok"}):
        assert client.post(url, json=invalid, headers=manager_headers).status_code == 422

    response = client.post(url, json={"motif": "Client injoignable"}, headers=manager_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "ANNULEE"

    history = client.get(f"{DELIVERIES}/{delivery.id}/history", headers=manager_headers).json()
    assert [entry["new_status"] for entry in history] == ["EN_ATTENTE", "ANNULEE"]
    assert history[-1]["old_status"] == "EN_ATTENTE"
    assert history[-1]["motif"] == "Client injoignable"

    # Annuler deux fois est refusé.
    again = client.post(url, json={"motif": "Encore un motif"}, headers=manager_headers)
    assert again.status_code == 409


def test_assigned_delivery_can_be_cancelled(client, manager_headers, create_delivery):
    delivery = create_delivery(status=DeliveryStatus.AFFECTEE)
    response = client.post(
        f"{DELIVERIES}/{delivery.id}/cancel", json={"motif": "Commande annulée"}, headers=manager_headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ANNULEE"


def test_delivery_in_progress_cannot_be_cancelled(client, manager_headers, create_delivery):
    delivery = create_delivery(status=DeliveryStatus.EN_COURS)
    response = client.post(
        f"{DELIVERIES}/{delivery.id}/cancel", json={"motif": "Trop tard"}, headers=manager_headers
    )
    assert response.status_code == 409


def test_unknown_delivery_on_cancel_and_history(client, manager_headers):
    assert client.post(f"{DELIVERIES}/999999/cancel", json={"motif": "Motif"}, headers=manager_headers).status_code == 404
    assert client.get(f"{DELIVERIES}/999999/history", headers=manager_headers).status_code == 404
