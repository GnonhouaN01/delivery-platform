import json
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.core.permissions import RoleCode
from app.models import AuditLog, User
from app.models.enums import AuditAction, DeliveryStatus
from app.services import audit_service
from tests.conftest import TEST_PASSWORD
from tests.helpers import make_image

AUDIT = "/api/v1/audit-logs"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
USERS = "/api/v1/users"
DRIVERS = "/api/v1/drivers"
VEHICLES = "/api/v1/vehicles"
CUSTOMERS = "/api/v1/customers"
ADDRESSES = "/api/v1/addresses"
DELIVERIES = "/api/v1/deliveries"
MISSIONS = "/api/v1/missions"
REPORTS = "/api/v1/reports/deliveries/export"
NEW_PASSWORD = "Nouveau-Mot-De-Passe-34"
RESET_PASSWORD = "Reinitialise-Mot-De-Passe-56"


@pytest.fixture
def admin(create_user):
    return create_user(email="admin@example.com", role_code=RoleCode.ADMIN)


@pytest.fixture
def admin_headers(admin, auth_headers):
    return auth_headers("admin@example.com")


def audit(client, headers, **params):
    params.setdefault("limit", 200)
    response = client.get(AUDIT, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def entries(items, action):
    return [item for item in items if item["action"] == action]


def one(items, action):
    [item] = entries(items, action)
    return item


def do_login(client, email, password=TEST_PASSWORD):
    return client.post(LOGIN, data={"username": email, "password": password})


def test_only_administrators_can_read_the_audit_log(client, admin_headers, manager_headers, create_driver, auth_headers):
    create_driver()
    assert client.get(AUDIT, headers=admin_headers).status_code == 200
    assert client.get(AUDIT, headers=manager_headers).status_code == 403
    assert client.get(AUDIT, headers=auth_headers("driver@example.com")).status_code == 403
    assert client.get(AUDIT).status_code == 401


def test_authentication_events_are_audited(client, create_user, admin_headers):
    driver = create_user(email="driver@example.com")
    inactive = create_user(email="old@example.com", is_active=False)

    assert do_login(client, "driver@example.com", "mauvais").status_code == 401
    assert do_login(client, "inconnu@example.com").status_code == 401
    assert do_login(client, "old@example.com").status_code == 403
    tokens = do_login(client, "driver@example.com").json()
    assert client.post(REFRESH, json={"refresh_token": tokens["refresh_token"]}).status_code == 200
    # Le premier jeton de renouvellement, déjà utilisé, est rejoué : vol possible.
    assert client.post(REFRESH, json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    fresh = do_login(client, "driver@example.com").json()
    assert client.post(LOGOUT, json={"refresh_token": fresh["refresh_token"]}).status_code == 204

    items = audit(client, admin_headers)
    failed = entries(items, "LOGIN_FAILED")
    assert sorted(item["actor_id"] is None for item in failed) == [False, True]  # compte connu, compte inconnu
    assert [item["actor_id"] for item in failed if item["actor_id"] is not None] == [driver.id]
    assert [item["actor_id"] for item in entries(items, "LOGIN_INACTIVE")] == [inactive.id]
    assert len(entries(items, "LOGIN_SUCCESS")) == 3  # l'administrateur + deux connexions du livreur
    assert [item["actor_id"] for item in entries(items, "REFRESH_REUSE_DETECTED")] == [driver.id]
    assert [item["actor_id"] for item in entries(items, "LOGOUT")] == [driver.id]


def test_administration_is_audited_without_secrets_or_personal_data(client, admin, admin_headers, create_user, auth_headers):
    driver_user = create_user(email="driver@example.com")
    driver_headers = auth_headers("driver@example.com")

    created = client.post(
        USERS,
        json={"nom": "Jean Kouassi", "email": "jean.kouassi@example.com", "password": NEW_PASSWORD, "role": "MANAGER"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    new_id = created.json()["id"]
    # Opération refusée : aucune trace de création.
    duplicate = client.post(
        USERS,
        json={"nom": "Autre", "email": "jean.kouassi@example.com", "password": NEW_PASSWORD, "role": "DRIVER"},
        headers=admin_headers,
    )
    assert duplicate.status_code == 409

    assert client.patch(f"{USERS}/{new_id}", json={"nom": "Jean Kouassi Junior", "role": "DRIVER"}, headers=admin_headers).status_code == 200
    assert client.post(f"{USERS}/{new_id}/reset-password", json={"new_password": RESET_PASSWORD}, headers=admin_headers).status_code == 204
    changed = client.post(
        f"{USERS}/me/change-password",
        json={"current_password": TEST_PASSWORD, "new_password": NEW_PASSWORD},
        headers=driver_headers,
    )
    assert changed.status_code == 204

    profile = client.post(DRIVERS, json={"user_id": driver_user.id, "telephone": "+225 01 02 03 04 05"}, headers=admin_headers).json()
    assert client.patch(f"{DRIVERS}/{profile['id']}", json={"status": "SUSPENDED", "telephone": "+225 07 08 09 10 11"}, headers=admin_headers).status_code == 200

    vehicle = client.post(
        VEHICLES,
        json={"immatriculation": "1234 AB 01", "marque": "Toyota", "modele": "Hilux", "type": "VAN", "capacity_kg": 1000},
        headers=admin_headers,
    ).json()
    assert client.patch(f"{VEHICLES}/{vehicle['id']}", json={"status": "MAINTENANCE", "capacity_kg": 500}, headers=admin_headers).status_code == 200

    customer = client.post(CUSTOMERS, json={"nom": "Awa Traoré", "telephone": "0102030405", "email": "awa@example.com"}, headers=admin_headers).json()
    assert client.patch(f"{CUSTOMERS}/{customer['id']}", json={"nom": "Awa Traoré-Koné"}, headers=admin_headers).status_code == 200
    address = client.post(ADDRESSES, json={"customer_id": customer["id"], "libelle": "Domicile", "adresse": "Cocody, Riviera 2"}, headers=admin_headers).json()
    assert client.patch(f"{ADDRESSES}/{address['id']}", json={"libelle": "Maison"}, headers=admin_headers).status_code == 200

    items = audit(client, admin_headers)

    def check(action, target_type, target_id, actor_id, details):
        item = one(items, action)
        assert (item["actor_id"], item["target_type"], item["target_id"], item["details"]) == (
            actor_id, target_type, target_id, details,
        )

    check("USER_CREATED", "user", new_id, admin.id, {"role": "MANAGER"})
    check("USER_UPDATED", "user", new_id, admin.id, {"fields": ["nom", "role"], "role": "DRIVER"})
    check("PASSWORD_RESET", "user", new_id, admin.id, {})
    check("PASSWORD_CHANGED", "user", driver_user.id, driver_user.id, {})
    check("DRIVER_CREATED", "driver", profile["id"], admin.id, {"user_id": driver_user.id})
    check("DRIVER_UPDATED", "driver", profile["id"], admin.id, {"fields": ["status", "telephone"], "status": "SUSPENDED"})
    check("VEHICLE_CREATED", "vehicle", vehicle["id"], admin.id, {"type": "VAN"})
    check("VEHICLE_UPDATED", "vehicle", vehicle["id"], admin.id, {"fields": ["capacity_kg", "status"], "status": "MAINTENANCE"})
    check("CUSTOMER_CREATED", "customer", customer["id"], admin.id, {})
    check("CUSTOMER_UPDATED", "customer", customer["id"], admin.id, {"fields": ["nom"]})
    check("ADDRESS_CREATED", "address", address["id"], admin.id, {"customer_id": customer["id"]})
    check("ADDRESS_UPDATED", "address", address["id"], admin.id, {"fields": ["libelle"]})

    # Jamais de secret ni de donnée personnelle dans le journal.
    blob = json.dumps(items, ensure_ascii=False)
    for forbidden in (
        NEW_PASSWORD, RESET_PASSWORD, TEST_PASSWORD, "jean.kouassi@example.com", "awa@example.com",
        "Jean Kouassi", "Awa Traoré", "0102030405", "0708091011", "Riviera", "1234AB01",
    ):
        assert forbidden not in blob


def test_operations_and_cancellations_are_audited(
    client, admin, admin_headers, create_delivery, create_driver, create_vehicle
):
    first, second = create_delivery(), create_delivery()
    driver, vehicle = create_driver(), create_vehicle()
    assign = f"{DELIVERIES}/{first.id}/assign"
    body = {"driver_id": driver.id, "vehicle_id": vehicle.id}

    assert client.post(assign, json=body, headers=admin_headers).status_code == 200
    assert client.post(f"{DELIVERIES}/{first.id}/unassign", headers=admin_headers).status_code == 200
    assert client.post(assign, json=body, headers=admin_headers).status_code == 200
    cancelled = client.post(f"{DELIVERIES}/{first.id}/cancel", json={"motif": "Commande annulée"}, headers=admin_headers)
    assert cancelled.status_code == 200
    assert client.post(f"{DELIVERIES}/{second.id}/cancel", json={"motif": "Doublon de commande"}, headers=admin_headers).status_code == 200

    items = audit(client, admin_headers)
    assigned = entries(items, "DELIVERY_ASSIGNED")
    assert len(assigned) == 2
    assert all((item["actor_id"], item["target_type"], item["target_id"]) == (admin.id, "delivery", first.id) for item in assigned)
    assert assigned[0]["details"] == {"driver_id": driver.id, "vehicle_id": vehicle.id}
    assert one(items, "DELIVERY_UNASSIGNED")["details"] == {"driver_id": driver.id, "vehicle_id": vehicle.id}

    by_target = {item["target_id"]: item["details"] for item in entries(items, "DELIVERY_CANCELLED")}
    assert by_target == {first.id: {"was_assigned": True}, second.id: {"was_assigned": False}}

    # Le motif reste dans l'historique des statuts : il n'est pas copié dans le journal.
    blob = json.dumps(items, ensure_ascii=False)
    assert "Commande annulée" not in blob and "Doublon" not in blob


def test_sensitive_reads_and_exports_are_audited(
    client, admin, admin_headers, create_mission, create_location, auth_headers
):
    mission = create_mission(status=DeliveryStatus.EN_COURS)
    create_location(mission.driver, mission.delivery)
    driver_headers = auth_headers("driver@example.com")
    upload = client.post(
        f"{MISSIONS}/{mission.delivery.id}/proofs/upload",
        data={"type": "PHOTO"},
        files={"file": ("p.png", make_image("PNG"), "image/png")},
        headers=driver_headers,
    )
    proof_id = upload.json()["id"]

    assert client.get(REPORTS, params={"format": "csv", "status": "LIVREE"}, headers=admin_headers).status_code == 200
    assert client.get(REPORTS, params={"format": "pdf"}, headers=admin_headers).status_code == 200
    assert client.get(f"{DRIVERS}/{mission.driver.id}/locations", headers=admin_headers).status_code == 200
    assert client.get(f"{DELIVERIES}/{mission.delivery.id}/proofs/{proof_id}/file", headers=admin_headers).status_code == 200
    assert client.get(f"{MISSIONS}/{mission.delivery.id}/proofs/{proof_id}/file", headers=driver_headers).status_code == 200
    # Un accès refusé ou introuvable n'est pas un accès : aucune trace.
    assert client.get(f"{DELIVERIES}/{mission.delivery.id}/proofs/999999/file", headers=admin_headers).status_code == 404

    items = audit(client, admin_headers)
    exports = {item["details"]["format"]: item["details"] for item in entries(items, "REPORT_EXPORTED")}
    assert exports["csv"] == {"format": "csv", "rows": 0, "filtered_by": ["status"]}
    assert exports["pdf"]["filtered_by"] == []
    assert all(item["actor_id"] == admin.id for item in entries(items, "REPORT_EXPORTED"))

    views = one(items, "DRIVER_LOCATIONS_VIEWED")
    assert (views["actor_id"], views["target_id"], views["details"]) == (admin.id, mission.driver.id, {"returned": 1, "total": 1})

    viewed = entries(items, "PROOF_FILE_VIEWED")
    assert sorted(item["actor_id"] for item in viewed) == sorted([admin.id, mission.driver.user_id])
    assert all(item["details"] == {"proof_id": proof_id} for item in viewed)


def test_rows_keep_correlation_and_actor_without_ip(client, create_user, admin_headers, db_session):
    driver = create_user(email="driver@example.com")
    response = client.post(
        LOGIN,
        data={"username": "driver@example.com", "password": "mauvais"},
        headers={"X-Forwarded-For": "192.0.2.13", "X-Request-ID": "client-supplied-id"},
    )
    request_id = response.headers["x-request-id"]
    assert re.fullmatch(r"[0-9a-f]{32}", request_id)
    assert do_login(client, "driver@example.com", "mauvais").headers["x-request-id"] != request_id

    item = next(i for i in audit(client, admin_headers, action="LOGIN_FAILED") if i["request_id"] == request_id)
    row = db_session.get(AuditLog, item["id"])
    assert row.ip is None and item["ip"] is None
    assert row.actor_id == item["actor_id"] == driver.id
    assert row.request_id == item["request_id"] == request_id


def test_a_change_is_never_saved_without_its_audit_entry(client, admin_headers, db_session, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr(audit_service, "record", broken)
    with pytest.raises(RuntimeError):
        client.post(
            USERS,
            json={"nom": "Nouveau", "email": "nouveau@example.com", "password": NEW_PASSWORD, "role": "DRIVER"},
            headers=admin_headers,
        )
    created = db_session.scalar(select(func.count()).select_from(User).where(User.email == "nouveau@example.com"))
    assert created == 0


def test_filters_pagination_and_validation(client, create_user, admin, admin_headers):
    driver = create_user(email="driver@example.com")
    do_login(client, "driver@example.com", "mauvais")
    do_login(client, "driver@example.com", "encore mauvais")
    do_login(client, "driver@example.com")

    everything = audit(client, admin_headers)
    ids = [item["id"] for item in everything]
    assert ids == sorted(ids, reverse=True)  # la plus récente d'abord

    assert len(entries(audit(client, admin_headers, action="LOGIN_FAILED"), "LOGIN_FAILED")) == 2
    only_driver = audit(client, admin_headers, actor_id=driver.id)
    assert {item["actor_id"] for item in only_driver} == {driver.id}
    assert len(only_driver) == 3
    assert audit(client, admin_headers, target_type="user", target_id=driver.id) == []

    assert audit(client, admin_headers, date_from="2099-01-01T00:00:00Z") == []
    page = client.get(AUDIT, params={"limit": 2}, headers=admin_headers).json()
    assert (len(page["items"]), page["total"]) == (2, len(everything))

    for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}, {"offset": "x"},
                   {"inconnu": "x"}, {"action": "AUTRE"}, {"date_from": "2030-01-01T00:00:00"},
                   {"date_to": "2030-01-01T00:00:00"},
                   {"date_from": "2030-02-01T00:00:00Z", "date_to": "2030-01-01T00:00:00Z"}):
        assert client.get(AUDIT, params=params, headers=admin_headers).status_code == 422


def test_created_at_is_generated_by_postgres_and_returned_with_timezone(client, admin_headers, db_session):
    transaction_time = db_session.scalar(select(func.now()))
    audit_service.record(db_session, AuditAction.CUSTOMER_CREATED, actor_id=None)
    db_session.flush()
    row = db_session.scalar(select(AuditLog).where(AuditLog.action == AuditAction.CUSTOMER_CREATED))
    assert row.created_at == transaction_time
    assert row.created_at.utcoffset() is not None
    db_session.commit()

    item = one(audit(client, admin_headers, action="CUSTOMER_CREATED"), "CUSTOMER_CREATED")
    exposed = datetime.fromisoformat(item["created_at"])
    assert exposed.utcoffset() is not None
    assert item["id"] == row.id and exposed == transaction_time


def test_date_filters_include_both_exact_bounds(client, admin_headers, db_session):
    start = datetime(2025, 2, 3, 8, tzinfo=UTC)
    end = start + timedelta(hours=1)
    timestamps = [start - timedelta(microseconds=1), start, end, end + timedelta(microseconds=1)]
    rows = [AuditLog(action=AuditAction.CUSTOMER_CREATED, created_at=stamp) for stamp in timestamps]
    db_session.add_all(rows)
    db_session.commit()

    items = audit(client, admin_headers, action="CUSTOMER_CREATED",
                  date_from="2025-02-03T09:00:00+01:00", date_to=end.isoformat())
    assert [item["id"] for item in items] == [rows[2].id, rows[1].id]


def test_offset_pages_keep_filtered_total_and_break_ties_by_id(client, admin_headers, db_session):
    stamp = datetime(2025, 2, 3, 8, tzinfo=UTC)
    rows = [AuditLog(action=AuditAction.CUSTOMER_CREATED, created_at=when) for when in
            (stamp, stamp, stamp + timedelta(seconds=1), stamp - timedelta(seconds=1))]
    db_session.add_all(rows)
    db_session.add(AuditLog(action=AuditAction.ADDRESS_CREATED, created_at=stamp))
    db_session.commit()

    def page(offset):
        response = client.get(AUDIT, params={"action": "CUSTOMER_CREATED", "limit": 2, "offset": offset},
                              headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        assert (body["total"], body["limit"], body["offset"]) == (4, 2, offset)
        return [item["id"] for item in body["items"]]

    first, second = page(0), page(2)
    assert first == [rows[2].id, rows[1].id]
    assert second == [rows[0].id, rows[3].id]
    assert set(first).isdisjoint(second)
    assert page(5) == []


def test_unsafe_audit_details_are_dropped_without_losing_the_event(client, admin, admin_headers, db_session):
    audit_service.record(
        db_session, AuditAction.USER_UPDATED, actor_id=admin.id, target_type="user", target_id=admin.id,
        details={"role": "secret-in-a-role", "fields": ["nom", {"token": "nested-secret"}],
                 "is_active": True, "password": "fake-password", "latitude": 5.1234},
    )
    audit_service.record(
        db_session, AuditAction.REPORT_EXPORTED, actor_id=admin.id,
        details={"format": "csv", "rows": True, "filtered_by": ["status", "arbitrary text"]},
    )
    audit_service.record(
        db_session, AuditAction.PROOF_FILE_VIEWED, actor_id=admin.id,
        details={"proof_id": "7", "file_key": "private-file"},
    )
    db_session.commit()

    for action, expected in ((AuditAction.USER_UPDATED, {"is_active": True}),
                             (AuditAction.REPORT_EXPORTED, {"format": "csv"}),
                             (AuditAction.PROOF_FILE_VIEWED, {})):
        row = db_session.scalar(select(AuditLog).where(AuditLog.action == action))
        item = one(audit(client, admin_headers, action=action.value), action.value)
        assert row.details == item["details"] == expected
        assert row.actor_id == item["actor_id"] == admin.id
    assert item["ip"] is None


def test_audit_api_masks_legacy_ip_and_details(client, admin_headers, db_session):
    row = AuditLog(action=AuditAction.REPORT_EXPORTED, ip="2001:db8::123",
                   details={"format": "pdf", "rows": -3, "token": "legacy-secret"})
    db_session.add(row)
    db_session.commit()

    item = one(audit(client, admin_headers, action="REPORT_EXPORTED"), "REPORT_EXPORTED")
    assert item["id"] == row.id
    assert item["ip"] is None
    assert item["details"] == {"format": "pdf"}
    assert row.ip == "2001:db8::123" and row.details["token"] == "legacy-secret"
