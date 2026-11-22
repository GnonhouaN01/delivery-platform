import re
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.core.config import get_settings
from app.models.enums import DeliveryStatus, DriverAvailability, VehicleStatus
from app.repositories import proof_repository
from tests.helpers import make_image, make_jpeg_with_exif

MISSIONS = "/api/v1/missions"
DELIVERIES = "/api/v1/deliveries"
DRIVER_EMAIL = "driver@example.com"
NAME_PROOF = {"type": "RECIPIENT_NAME", "recipient_name": "Awa Traoré"}


def upload(client, headers, delivery, proof_type, content, filename="proof.png",
           content_type="image/png"):
    return client.post(
        f"{MISSIONS}/{delivery.id}/proofs/upload",
        data={"type": proof_type},
        files={"file": (filename, content, content_type)},
        headers=headers,
    )


def stored_files():
    folder = Path(get_settings().storage_dir) / "proofs"
    return [path for path in folder.glob("*") if path.is_file()]


@pytest.fixture
def started(create_mission):
    return create_mission(status=DeliveryStatus.EN_COURS)


@pytest.fixture
def headers(started, auth_headers):
    return auth_headers(DRIVER_EMAIL)


def test_driver_uploads_a_png_signature(client, started, headers):
    response = upload(
        client, headers, started.delivery, "SIGNATURE", make_image("PNG"),
        filename="../../evil.php.png",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["type"] == "SIGNATURE"
    assert body["has_file"] is True
    assert body["content_type"] == "image/png"
    assert body["size_bytes"] > 0
    assert body["recipient_name"] is None
    assert "file_key" not in body

    files = stored_files()
    assert len(files) == 1
    # Nom généré par le serveur : jamais celui envoyé par le client.
    assert re.fullmatch(r"[0-9a-f]{32}\.png", files[0].name)


def test_a_signature_alone_is_enough_to_complete(client, started, headers):
    url = f"{MISSIONS}/{started.delivery.id}"
    assert client.post(f"{url}/complete", headers=headers).status_code == 422  # aucune preuve

    assert upload(client, headers, started.delivery, "SIGNATURE", make_image("PNG")).status_code == 201
    done = client.post(f"{url}/complete", headers=headers)
    assert done.status_code == 200
    assert done.json()["status"] == "LIVREE"


def test_a_photo_alone_does_not_prove_the_delivery(client, started, headers):
    assert upload(client, headers, started.delivery, "PHOTO", make_image("JPEG"),
                  "p.jpg", "image/jpeg").status_code == 201
    assert client.post(f"{MISSIONS}/{started.delivery.id}/complete", headers=headers).status_code == 422


def test_the_content_is_checked_not_the_declared_type(client, started, headers):
    delivery = started.delivery
    # Vraie image PNG, mais type et extension mensongers : acceptée (on lit le contenu).
    ok = upload(client, headers, delivery, "PHOTO", make_image("PNG"), "x.txt", "text/plain")
    assert ok.status_code == 201
    assert ok.json()["content_type"] == "image/png"

    # Faux PNG : refusé.
    assert upload(client, headers, delivery, "PHOTO", make_image("GIF"), "x.png", "image/png").status_code == 415
    assert upload(client, headers, delivery, "PHOTO", b"not an image", "x.png", "image/png").status_code == 415
    assert upload(client, headers, delivery, "PHOTO", b"", "x.png", "image/png").status_code == 415
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"
    assert upload(client, headers, delivery, "PHOTO", svg, "x.svg", "image/svg+xml").status_code == 415
    assert len(stored_files()) == 1  # rien d'autre n'a été enregistré


def test_a_signature_must_be_a_png_but_a_photo_may_be_a_jpeg(client, started, headers):
    jpeg = make_image("JPEG")
    assert upload(client, headers, started.delivery, "SIGNATURE", jpeg, "s.jpg", "image/jpeg").status_code == 415
    photo = upload(client, headers, started.delivery, "PHOTO", jpeg, "p.jpg", "image/jpeg")
    assert photo.status_code == 201
    assert photo.json()["content_type"] == "image/jpeg"


def test_size_and_dimension_limits(client, started, headers, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "signature_max_bytes", 10)
    assert upload(client, headers, started.delivery, "SIGNATURE", make_image("PNG")).status_code == 413

    monkeypatch.setattr(settings, "image_max_pixels", 100)  # l'image fait 40 x 20 = 800 pixels
    assert upload(client, headers, started.delivery, "PHOTO", make_image("PNG")).status_code == 413
    assert stored_files() == []


def test_quotas_protect_the_storage(client, started, headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_photos_per_delivery", 2)
    delivery = started.delivery

    assert upload(client, headers, delivery, "SIGNATURE", make_image("PNG")).status_code == 201
    assert upload(client, headers, delivery, "SIGNATURE", make_image("PNG")).status_code == 409

    assert upload(client, headers, delivery, "PHOTO", make_image("PNG")).status_code == 201
    assert upload(client, headers, delivery, "PHOTO", make_image("PNG")).status_code == 201
    assert upload(client, headers, delivery, "PHOTO", make_image("PNG")).status_code == 409


def test_files_can_only_be_added_during_the_mission(client, create_mission, auth_headers):
    pending = create_mission()  # AFFECTEE : pas encore démarrée
    headers = auth_headers(DRIVER_EMAIL)
    assert upload(client, headers, pending.delivery, "SIGNATURE", make_image("PNG")).status_code == 409

    started = create_mission(
        driver=pending.driver, vehicle=pending.vehicle, status=DeliveryStatus.LIVREE
    )
    assert upload(client, headers, started.delivery, "SIGNATURE", make_image("PNG")).status_code == 409


@pytest.mark.parametrize("fields", [{}, {"type": "RECIPIENT_NAME"}, {"type": "AUTRE"}])
def test_invalid_upload_forms_are_422(client, started, headers, fields):
    response = client.post(
        f"{MISSIONS}/{started.delivery.id}/proofs/upload",
        data=fields,
        files={"file": ("p.png", make_image("PNG"), "image/png")},
        headers=headers,
    )
    assert response.status_code == 422

    missing_file = client.post(
        f"{MISSIONS}/{started.delivery.id}/proofs/upload", data={"type": "PHOTO"}, headers=headers
    )
    assert missing_file.status_code == 422


def test_download_is_restricted_to_the_owner_and_the_staff(
    client, started, headers, manager_headers, create_mission, create_driver, create_vehicle,
    auth_headers,
):
    delivery = started.delivery
    created = upload(client, headers, delivery, "PHOTO", make_image("PNG", size=(30, 10)))
    proof_id = created.json()["id"]
    driver_url = f"{MISSIONS}/{delivery.id}/proofs/{proof_id}/file"
    staff_url = f"{DELIVERIES}/{delivery.id}/proofs/{proof_id}/file"

    # Le livreur concerné
    mine = client.get(driver_url, headers=headers)
    assert mine.status_code == 200
    assert mine.headers["content-type"] == "image/png"
    assert mine.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in mine.headers["cache-control"]
    assert Image.open(BytesIO(mine.content)).size == (30, 10)

    # Le personnel
    staff = client.get(staff_url, headers=manager_headers)
    assert staff.status_code == 200
    assert staff.content == mine.content

    # Pas d'accès sans authentification, ni du livreur à la route du personnel
    assert client.get(driver_url).status_code == 401
    assert client.get(staff_url).status_code == 401
    assert client.get(staff_url, headers=headers).status_code == 403

    # Un autre livreur, même en changeant seulement les identifiants
    other = create_mission(
        driver=create_driver(email="other@example.com", availability=DriverAvailability.BUSY),
        vehicle=create_vehicle(immatriculation="9999ZZ99", status=VehicleStatus.ASSIGNED),
        status=DeliveryStatus.EN_COURS,
    )
    other_headers = auth_headers("other@example.com")
    assert client.get(driver_url, headers=other_headers).status_code == 404
    # Sa propre mission, mais la preuve de quelqu'un d'autre
    crossed = f"{MISSIONS}/{other.delivery.id}/proofs/{proof_id}/file"
    assert client.get(crossed, headers=other_headers).status_code == 404

    assert client.get(f"{MISSIONS}/{delivery.id}/proofs/999999/file", headers=headers).status_code == 404


def test_a_name_proof_has_no_file(client, started, headers):
    created = client.post(f"{MISSIONS}/{started.delivery.id}/proofs", json=NAME_PROOF, headers=headers)
    assert created.status_code == 201
    assert created.json()["has_file"] is False
    url = f"{MISSIONS}/{started.delivery.id}/proofs/{created.json()['id']}/file"
    assert client.get(url, headers=headers).status_code == 404


def test_uploaded_photo_has_its_metadata_removed(client, started, headers):
    created = upload(
        client, headers, started.delivery, "PHOTO", make_jpeg_with_exif(), "p.jpg", "image/jpeg"
    )
    assert created.status_code == 201
    url = f"{MISSIONS}/{started.delivery.id}/proofs/{created.json()['id']}/file"
    downloaded = client.get(url, headers=headers).content
    assert Image.open(BytesIO(downloaded)).getexif().get(0x010F) is None


def test_proof_lists_show_files_without_internal_keys(client, started, headers, manager_headers):
    client.post(f"{MISSIONS}/{started.delivery.id}/proofs", json=NAME_PROOF, headers=headers)
    upload(client, headers, started.delivery, "SIGNATURE", make_image("PNG"))

    for url, auth in (
        (f"{MISSIONS}/{started.delivery.id}/proofs", headers),
        (f"{DELIVERIES}/{started.delivery.id}/proofs", manager_headers),
    ):
        items = client.get(url, headers=auth).json()
        assert sorted(item["type"] for item in items) == ["RECIPIENT_NAME", "SIGNATURE"]
        assert sorted(item["has_file"] for item in items) == [False, True]
        assert all("file_key" not in item for item in items)


def test_a_failed_database_write_leaves_no_orphan_file(client, started, headers, monkeypatch):
    def broken_create(*args, **kwargs):
        raise RuntimeError("database down")

    monkeypatch.setattr(proof_repository, "create", broken_create)
    with pytest.raises(RuntimeError):
        upload(client, headers, started.delivery, "SIGNATURE", make_image("PNG"))
    assert stored_files() == []