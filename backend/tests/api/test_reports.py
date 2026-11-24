import csv
import io
import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import update

from app.core.config import get_settings
from app.models import Assignment, DeliveryStatusHistory
from app.models.enums import DeliveryStatus

LIST = "/api/v1/reports/deliveries"
EXPORT = "/api/v1/reports/deliveries/export"
S = DeliveryStatus


def add_assignment(db_session, delivery, driver, vehicle, hours_ago_start, hours_ago_end):
    now = datetime.now(UTC)
    db_session.add(
        Assignment(
            delivery_id=delivery.id, driver_id=driver.id, vehicle_id=vehicle.id,
            assigned_by_id=delivery.created_by_id,
            started_at=now - timedelta(hours=hours_ago_start), ended_at=now - timedelta(hours=hours_ago_end),
        )
    )
    db_session.commit()


def add_reason(db_session, delivery, new_status, motif):
    db_session.add(
        DeliveryStatusHistory(
            delivery_id=delivery.id, old_status=S.EN_COURS, new_status=new_status,
            motif=motif, changed_by_id=delivery.created_by_id,
        )
    )
    db_session.commit()


@pytest.fixture
def dataset(db_session, create_delivery, create_driver, create_vehicle):
    now = datetime.now(UTC)
    driver1, driver2 = create_driver(email="d1@example.com"), create_driver(email="d2@example.com")
    vehicle1, vehicle2 = create_vehicle(immatriculation="1111AA01"), create_vehicle(immatriculation="2222BB02")

    late = create_delivery(status=S.EN_ATTENTE, date_souhaitee=now - timedelta(hours=1))
    delivered = create_delivery(status=S.LIVREE, date_souhaitee=now - timedelta(hours=24))
    failed = create_delivery(status=S.ECHEC, date_souhaitee=now - timedelta(hours=25))
    cancelled = create_delivery(status=S.ANNULEE, date_souhaitee=now - timedelta(hours=26))
    add_assignment(db_session, delivered, driver1, vehicle1, 24, 23)
    add_assignment(db_session, failed, driver2, vehicle2, 25, 24)
    add_reason(db_session, failed, S.ECHEC, "Destinataire absent")
    add_reason(db_session, cancelled, S.ANNULEE, "Commande annulée")
    return SimpleNamespace(
        now=now, late=late, delivered=delivered, failed=failed, cancelled=cancelled,
        driver1=driver1, driver2=driver2, vehicle1=vehicle1, vehicle2=vehicle2,
    )


def rows_by_reference(client, headers, **params):
    response = client.get(LIST, params=params, headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    return body, {item["reference"]: item for item in body["items"]}


def parse_csv(response, delimiter=";"):
    text = response.content.decode("utf-8")
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter))


def test_reports_are_reserved_to_staff(client, create_driver, auth_headers):
    create_driver()
    headers = auth_headers("driver@example.com")
    for url in (LIST, EXPORT):
        assert client.get(url, headers=headers).status_code == 403
        assert client.get(url).status_code == 401


def test_report_rows_describe_each_delivery(client, manager_headers, dataset):
    body, rows = rows_by_reference(client, manager_headers)
    assert body["total"] == 4

    delivered = rows[dataset.delivered.reference]
    assert delivered["driver_nom"] == "Test User"
    assert delivered["vehicle_plate"] == "1111AA01"
    assert delivered["started_at"] is not None and delivered["ended_at"] is not None
    assert delivered["is_late"] is False

    failed = rows[dataset.failed.reference]
    assert (failed["status"], failed["motif"], failed["vehicle_plate"]) == ("ECHEC", "Destinataire absent", "2222BB02")

    cancelled = rows[dataset.cancelled.reference]
    assert (cancelled["motif"], cancelled["driver_nom"], cancelled["vehicle_plate"]) == ("Commande annulée", None, None)

    late = rows[dataset.late.reference]
    assert late["is_late"] is True
    assert 59 <= late["delay_minutes"] <= 62
    # Données minimales : rien sur le client dans le rapport.
    assert set(late) == {
        "delivery_id", "reference", "status", "date_souhaitee", "driver_nom", "vehicle_plate",
        "started_at", "ended_at", "is_late", "delay_minutes", "motif",
    }


def test_report_filters_sorting_and_pagination(client, manager_headers, dataset):
    now = dataset.now

    def references(**params):
        return [item["reference"] for item in rows_by_reference(client, manager_headers, **params)[0]["items"]]

    assert references()[0] == dataset.late.reference  # la plus récente d'abord
    assert references(status="ECHEC") == [dataset.failed.reference]
    assert references(driver_id=dataset.driver1.id) == [dataset.delivered.reference]
    assert references(vehicle_id=dataset.vehicle2.id) == [dataset.failed.reference]
    assert references(late_only="true") == [dataset.late.reference]
    assert len(references(date_from=(now - timedelta(hours=24, minutes=30)).isoformat())) == 2
    assert len(references(date_to=(now - timedelta(hours=24, minutes=30)).isoformat())) == 2

    page = rows_by_reference(client, manager_headers, limit=2)[0]
    assert (page["total"], len(page["items"])) == (4, 2)
    assert len(rows_by_reference(client, manager_headers, limit=2, offset=2)[0]["items"]) == 2

    for params in ({"limit": 1000}, {"inconnu": "x"}, {"status": "AUTRE"}, {"date_from": "2030-01-01T00:00:00"}):
        assert client.get(LIST, params=params, headers=manager_headers).status_code == 422
    assert client.get(LIST, params={"driver_id": 999999}, headers=manager_headers).status_code == 404


def test_csv_export(client, manager_headers, dataset):
    response = client.get(EXPORT, params={"format": "csv"}, headers=manager_headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert re.fullmatch(r'attachment; filename="livraisons_\d{4}-\d{2}-\d{2}\.csv"', response.headers["content-disposition"])
    assert "no-store" in response.headers["cache-control"]
    assert response.headers["x-content-type-options"] == "nosniff"

    rows = parse_csv(response)
    assert rows[0][0] == "Référence"
    assert len(rows) == 5  # en-tête + 4 livraisons
    by_reference = {row[0]: row for row in rows[1:]}
    assert by_reference[dataset.delivered.reference][1] == "Livrée"
    assert by_reference[dataset.failed.reference][1] == "Échec"
    assert by_reference[dataset.failed.reference][8] == "Destinataire absent"
    assert by_reference[dataset.late.reference][7].startswith("oui (")


def test_csv_export_respects_filters_and_delimiter(client, manager_headers, dataset):
    response = client.get(EXPORT, params={"format": "csv", "status": "LIVREE", "delimiter": "comma"}, headers=manager_headers)
    rows = parse_csv(response, delimiter=",")
    assert [row[0] for row in rows[1:]] == [dataset.delivered.reference]


def test_csv_export_neutralizes_formulas(client, db_session, manager_headers, dataset, create_delivery):
    dataset.driver1.user.nom = '=HYPERLINK("http://evil.example")'
    db_session.commit()
    extra = create_delivery(status=S.ANNULEE, date_souhaitee=dataset.now - timedelta(hours=27))
    add_reason(db_session, extra, S.ANNULEE, "@SUM(1+1)")

    rows = parse_csv(client.get(EXPORT, params={"format": "csv"}, headers=manager_headers))
    cells = [cell for row in rows for cell in row]
    assert "'=HYPERLINK(\"http://evil.example\")" in cells
    assert "'@SUM(1+1)" in cells
    assert not any(cell.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) for cell in cells)


def test_pdf_export(client, db_session, manager_headers, dataset, create_delivery):
    hostile = "Échec <b>gras</b> & <font color='red'>rouge</font> <img src='http://evil.example/x.png'/> 😀 日本語"
    extra = create_delivery(status=S.ANNULEE, date_souhaitee=dataset.now - timedelta(hours=27))
    add_reason(db_session, extra, S.ANNULEE, hostile)

    response = client.get(EXPORT, params={"format": "pdf"}, headers=manager_headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert re.fullmatch(r'attachment; filename="livraisons_\d{4}-\d{2}-\d{2}\.pdf"', response.headers["content-disposition"])
    assert response.content.startswith(b"%PDF")
    assert b"%%EOF" in response.content[-64:]


def test_empty_selection_still_produces_valid_files(client, manager_headers):
    csv_response = client.get(EXPORT, params={"format": "csv"}, headers=manager_headers)
    assert len(parse_csv(csv_response)) == 1  # en-tête seul
    pdf_response = client.get(EXPORT, params={"format": "pdf"}, headers=manager_headers)
    assert pdf_response.content.startswith(b"%PDF")


def test_exports_are_capped(client, manager_headers, dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "report_max_rows", 3)
    too_big = client.get(EXPORT, params={"format": "csv"}, headers=manager_headers)
    assert too_big.status_code == 413
    assert client.get(EXPORT, params={"format": "csv", "status": "LIVREE"}, headers=manager_headers).status_code == 200

    monkeypatch.setattr(settings, "report_max_rows", 100)
    monkeypatch.setattr(settings, "pdf_max_rows", 3)
    assert client.get(EXPORT, params={"format": "csv"}, headers=manager_headers).status_code == 200  # limites distinctes
    assert client.get(EXPORT, params={"format": "pdf"}, headers=manager_headers).status_code == 413


def test_invalid_export_parameters_are_422(client, manager_headers):
    for params in ({"format": "xlsx"}, {"delimiter": "tab"}, {"inconnu": "x"}, {"date_from": "2030-01-01T00:00:00"}):
        assert client.get(EXPORT, params=params, headers=manager_headers).status_code == 422
    assert client.get(EXPORT, params={"driver_id": 999999}, headers=manager_headers).status_code == 404