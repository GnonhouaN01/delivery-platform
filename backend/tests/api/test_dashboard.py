from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.models import Assignment
from app.models.enums import DeliveryStatus, DriverAvailability, DriverStatus, VehicleStatus

SUMMARY = "/api/v1/dashboard/summary"
MISSIONS = "/api/v1/missions"
S = DeliveryStatus


def summary(client, headers, **params):
    response = client.get(SUMMARY, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def executed(db_session, delivery, driver, vehicle, *, released=False):
    """Affectation terminée : exécutée, ou libérée avant le départ (released=True)."""
    now = datetime.now(UTC)
    db_session.add(
        Assignment(
            delivery_id=delivery.id, driver_id=driver.id, vehicle_id=vehicle.id,
            assigned_by_id=delivery.created_by_id,
            started_at=None if released else now - timedelta(hours=2),
            ended_at=now - timedelta(hours=1),
        )
    )
    db_session.commit()


def test_dashboard_is_reserved_to_staff(client, create_driver, auth_headers):
    create_driver()
    assert client.get(SUMMARY, headers=auth_headers("driver@example.com")).status_code == 403
    assert client.get(SUMMARY).status_code == 401


def test_counts_by_status_period_and_success_rate(client, manager_headers, create_delivery):
    now = datetime.now(UTC)
    yesterday, soon, long_ago = now - timedelta(days=1), now + timedelta(days=1), now - timedelta(days=60)
    for status, date, how_many in (
        (S.LIVREE, yesterday, 3), (S.ECHEC, yesterday, 1), (S.ANNULEE, yesterday, 2),
        (S.EN_ATTENTE, soon, 1), (S.AFFECTEE, soon, 1), (S.EN_COURS, soon, 1),
        (S.LIVREE, long_ago, 5),  # hors de la période par défaut (30 jours)
    ):
        for _ in range(how_many):
            create_delivery(status=status, date_souhaitee=date)

    body = summary(client, manager_headers)
    assert body["deliveries"]["by_status"] == {
        "EN_ATTENTE": 1, "AFFECTEE": 1, "EN_COURS": 1, "LIVREE": 3, "ECHEC": 1, "ANNULEE": 2,
    }
    assert body["deliveries"]["total"] == 9
    assert body["success_rate_percent"] == 75.0  # 3 / (3 + 1) : les annulations sont exclues
    assert body["period"]["date_to"] is None
    assert body["period"]["date_from"] is not None

    wide = summary(client, manager_headers, date_from=(now - timedelta(days=90)).isoformat())
    assert wide["deliveries"]["by_status"]["LIVREE"] == 8
    assert wide["success_rate_percent"] == 88.9  # 8 / 9

    narrow = summary(client, manager_headers, date_from=(now - timedelta(days=90)).isoformat(),
                     date_to=(now - timedelta(days=30)).isoformat())
    assert narrow["deliveries"]["total"] == 5


def test_success_rate_is_null_when_nothing_is_closed(client, manager_headers, create_delivery):
    create_delivery(status=S.EN_ATTENTE)
    create_delivery(status=S.ANNULEE, date_souhaitee=datetime.now(UTC) - timedelta(days=1))
    body = summary(client, manager_headers)
    assert body["success_rate_percent"] is None
    assert body["deliveries"]["by_status"]["LIVREE"] == 0


def test_late_deliveries_use_the_configured_threshold(client, manager_headers, create_delivery, monkeypatch):
    now = datetime.now(UTC)
    late = create_delivery(status=S.EN_ATTENTE, date_souhaitee=now - timedelta(hours=1))
    create_delivery(status=S.AFFECTEE, date_souhaitee=now - timedelta(minutes=5))
    create_delivery(status=S.LIVREE, date_souhaitee=now - timedelta(hours=1))  # terminée : pas en retard

    body = summary(client, manager_headers)
    assert body["deliveries"]["late"] == 1
    [item] = body["late_deliveries"]
    assert item["reference"] == late.reference
    assert item["minutes_late"] >= 59

    monkeypatch.setattr(get_settings(), "late_after_minutes", 1)
    body = summary(client, manager_headers)
    assert body["deliveries"]["late"] == 2
    assert body["late_deliveries"][0]["reference"] == late.reference  # la plus ancienne d'abord


def test_recent_failures_show_the_reason(client, manager_headers, create_mission, auth_headers):
    mission = create_mission(status=S.EN_COURS)
    response = client.post(
        f"{MISSIONS}/{mission.delivery.id}/fail",
        json={"motif": "Destinataire absent"},
        headers=auth_headers("driver@example.com"),
    )
    assert response.status_code == 200

    body = summary(client, manager_headers)
    [failure] = body["recent_failures"]
    assert failure["reference"] == mission.delivery.reference
    assert failure["motif"] == "Destinataire absent"
    assert failure["failed_at"] is not None
    assert body["deliveries"]["by_status"]["ECHEC"] == 1


def test_filters_by_driver_and_vehicle(
    client, db_session, manager_headers, create_delivery, create_driver, create_vehicle
):
    yesterday = datetime.now(UTC) - timedelta(days=1)
    driver1, driver2 = create_driver(email="d1@example.com"), create_driver(email="d2@example.com")
    vehicle1, vehicle2 = create_vehicle(immatriculation="1111AA01"), create_vehicle(immatriculation="2222BB02")
    for _ in range(2):
        executed(db_session, create_delivery(status=S.LIVREE, date_souhaitee=yesterday), driver1, vehicle1)
    executed(db_session, create_delivery(status=S.ECHEC, date_souhaitee=yesterday), driver2, vehicle2)
    # Affectation libérée avant le départ : ne compte pour aucun livreur.
    executed(db_session, create_delivery(status=S.EN_ATTENTE, date_souhaitee=yesterday), driver1, vehicle1, released=True)

    assert summary(client, manager_headers)["deliveries"]["total"] == 4

    first = summary(client, manager_headers, driver_id=driver1.id)
    assert first["deliveries"]["by_status"]["LIVREE"] == 2
    assert first["deliveries"]["total"] == 2
    assert first["success_rate_percent"] == 100.0

    second = summary(client, manager_headers, vehicle_id=vehicle2.id)
    assert second["deliveries"]["by_status"]["ECHEC"] == 1
    assert second["success_rate_percent"] == 0.0

    assert summary(client, manager_headers, driver_id=driver1.id, vehicle_id=vehicle2.id)["deliveries"]["total"] == 0


def test_invalid_filters_are_rejected(client, manager_headers):
    assert client.get(SUMMARY, params={"driver_id": 999999}, headers=manager_headers).status_code == 404
    assert client.get(SUMMARY, params={"vehicle_id": 999999}, headers=manager_headers).status_code == 404
    assert client.get(SUMMARY, params={"inconnu": "x"}, headers=manager_headers).status_code == 422
    assert client.get(SUMMARY, params={"date_from": "2030-01-01T00:00:00"}, headers=manager_headers).status_code == 422
    reversed_range = {"date_from": "2030-02-01T00:00:00Z", "date_to": "2030-01-01T00:00:00Z"}
    assert client.get(SUMMARY, params=reversed_range, headers=manager_headers).status_code == 422


def test_resource_snapshots_are_counted_by_state(client, manager_headers, create_driver, create_vehicle):
    create_driver(email="a@example.com")
    create_driver(email="b@example.com", availability=DriverAvailability.BUSY)
    create_driver(email="c@example.com", availability=DriverAvailability.UNAVAILABLE)
    create_driver(email="d@example.com", status=DriverStatus.SUSPENDED, availability=DriverAvailability.UNAVAILABLE)
    create_driver(email="e@example.com", is_active=False)

    create_vehicle(immatriculation="1111AA01")
    create_vehicle(immatriculation="2222BB02", status=VehicleStatus.ASSIGNED)
    create_vehicle(immatriculation="3333CC03", status=VehicleStatus.MAINTENANCE)
    create_vehicle(immatriculation="4444DD04", status=VehicleStatus.UNAVAILABLE)
    create_vehicle(immatriculation="5555EE05", status=VehicleStatus.UNAVAILABLE, is_active=False)

    body = summary(client, manager_headers)
    assert body["drivers"] == {"available": 1, "busy": 1, "unavailable": 1, "suspended": 1, "inactive": 1}
    assert body["vehicles"] == {"available": 1, "assigned": 1, "maintenance": 1, "unavailable": 1, "inactive": 1}