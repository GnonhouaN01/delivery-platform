import pytest
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from app.api.deps import get_session_factory
from app.core.config import get_settings
from app.core.database import get_session
from app.core.permissions import RoleCode
from app.core.rate_limit import limiter
from app.core.security import hash_password
from app.main import app
from app.models import (
    Address, Base, Customer, Delivery, DeliveryStatusHistory,
    Driver, Role, User, Vehicle, Assignment, GPSLocation, Notification
)
from app.models.enums import (
    DeliveryStatus, DriverAvailability, DriverStatus, VehicleStatus, VehicleType, NotificationType
)
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace


TEST_DB_NAME = "fleet_test"
TEST_DB_LOCK_ID = 0x4241425944454C49
TEST_PASSWORD = "Un-Mot-De-Passe-12"

# Même serveur que la base de développement, mais une autre base.
test_database_url = make_url(get_settings().database_url).set(database=TEST_DB_NAME)
if test_database_url.host == "localhost":
    test_database_url = test_database_url.set(host="127.0.0.1")
test_engine = create_engine(test_database_url, connect_args={"connect_timeout": 5})


@pytest.fixture(scope="session")
def _prepare_database():
    assert test_engine.url.database == TEST_DB_NAME  # garde-fou avant drop_all
    lock_connection = test_engine.connect()
    lock_acquired = False
    try:
        lock_connection.execute(
            text("SELECT pg_advisory_lock(:lock_id)"), {"lock_id": TEST_DB_LOCK_ID}
        )
        lock_connection.commit()
        lock_acquired = True

        Base.metadata.drop_all(test_engine)
        Base.metadata.create_all(test_engine)
        yield
        Base.metadata.drop_all(test_engine)
    finally:
        try:
            if lock_acquired:
                lock_connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_id)"), {"lock_id": TEST_DB_LOCK_ID}
                )
                lock_connection.commit()
        finally:
            lock_connection.close()


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch):
    monkeypatch.setattr(limiter, "enabled", False)


@pytest.fixture
def db_session(_prepare_database):
    with Session(test_engine) as session:
        yield session
    # Nettoyage : chaque test repart de tables vides.
    with test_engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())


@pytest.fixture
def client(db_session):
    def override_get_session():
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def ensure_roles(session: Session) -> None:
    existing = set(session.scalars(select(Role.code)))
    for code in RoleCode:
        if code.value not in existing:
            session.add(Role(code=code.value, libelle=code.value))
    session.commit()


def login(client, email, password=TEST_PASSWORD):
    return client.post("/api/v1/auth/login", data={"username": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def create_user(db_session):
    def _create(
        email="driver@example.com",
        password=TEST_PASSWORD,
        role_code=RoleCode.DRIVER,
        is_active=True,
    ):
        ensure_roles(db_session)
        role = db_session.scalar(select(Role).where(Role.code == role_code.value))
        user = User(
            nom="Test User",
            email=email,
            password_hash=hash_password(password),
            role_id=role.id,
            is_active=is_active,
        )
        db_session.add(user)
        db_session.commit()
        return user

    return _create


@pytest.fixture
def auth_headers(client):
    def _headers(email, password=TEST_PASSWORD):
        response = login(client, email, password)
        assert response.status_code == 200, response.text
        return bearer(response.json()["access_token"])

    return _headers


@pytest.fixture
def create_driver(db_session, create_user):
    def _create(
        email="driver@example.com",
        telephone="+2250102030405",
        status=DriverStatus.ACTIVE,
        availability=DriverAvailability.AVAILABLE,
        is_active=True,
    ):
        user = create_user(email=email, role_code=RoleCode.DRIVER, is_active=is_active)
        driver = Driver(
            user_id=user.id, telephone=telephone, status=status, availability=availability
        )
        db_session.add(driver)
        db_session.commit()
        return driver

    return _create


@pytest.fixture
def create_vehicle(db_session):
    def _create(
        immatriculation="1234AB01",
        marque="Toyota",
        modele="Hilux",
        vehicle_type=VehicleType.VAN,
        capacity_kg=1000,
        status=VehicleStatus.AVAILABLE,
        is_active=True,
    ):
        vehicle = Vehicle(
            immatriculation=immatriculation,
            marque=marque,
            modele=modele,
            type=vehicle_type,
            capacity_kg=capacity_kg,
            status=status,
            is_active=is_active,
        )
        db_session.add(vehicle)
        db_session.commit()
        return vehicle

    return _create


@pytest.fixture
def manager_headers(create_user, auth_headers):
    create_user(email="manager@example.com", role_code=RoleCode.MANAGER)
    return auth_headers("manager@example.com")


@pytest.fixture
def create_customer(db_session):
    def _create(
        nom="Awa Traoré", telephone="+2250102030405", email=None, is_active=True
    ):
        customer = Customer(nom=nom, telephone=telephone, email=email, is_active=is_active)
        db_session.add(customer)
        db_session.commit()
        return customer

    return _create


@pytest.fixture
def create_address(db_session):
    def _create(
        customer_id=None,
        libelle="Domicile",
        adresse="Cocody, Riviera 2, rue des Jardins",
        latitude=None,
        longitude=None,
        is_active=True,
    ):
        address = Address(
            customer_id=customer_id,
            libelle=libelle,
            adresse=adresse,
            latitude=latitude,
            longitude=longitude,
            is_active=is_active,
        )
        db_session.add(address)
        db_session.commit()
        return address

    return _create

@pytest.fixture
def create_delivery(db_session, create_customer, create_address, create_user):
    def _create(
        status=DeliveryStatus.EN_ATTENTE,
        customer=None,
        pickup=None,
        destination=None,
        date_souhaitee=None,
        consignes=None,
    ):
        customer = customer or create_customer()
        pickup = pickup or create_address(libelle="Dépôt", adresse="Zone industrielle de Yopougon")
        destination = destination or create_address(
            customer_id=customer.id, libelle="Domicile", adresse="Cocody, Riviera 2"
        )
        creator = db_session.scalar(select(User).where(User.email == "seed@example.com"))
        if creator is None:
            creator = create_user(email="seed@example.com", role_code=RoleCode.ADMIN)

        delivery = Delivery(
            customer_id=customer.id,
            pickup_address_id=pickup.id,
            destination_address_id=destination.id,
            status=status,
            date_souhaitee=date_souhaitee or datetime.now(UTC) + timedelta(days=1),
            consignes=consignes,
            created_by_id=creator.id,
        )
        db_session.add(delivery)
        db_session.flush()
        db_session.add(
            DeliveryStatusHistory(
                delivery_id=delivery.id, old_status=None, new_status=status, changed_by_id=creator.id
            )
        )
        db_session.commit()
        return delivery

    return _create


@pytest.fixture
def create_mission(db_session, create_delivery, create_driver, create_vehicle):
    """Livraison déjà affectée : livreur BUSY, véhicule ASSIGNED, affectation active."""

    def _create(driver=None, vehicle=None, status=DeliveryStatus.AFFECTEE):
        driver = driver or create_driver(availability=DriverAvailability.BUSY)
        vehicle = vehicle or create_vehicle(status=VehicleStatus.ASSIGNED)
        delivery = create_delivery(status=status)
        now = datetime.now(UTC)
        active_assignments = db_session.scalars(
            select(Assignment).where(
                Assignment.ended_at.is_(None),
                (Assignment.driver_id == driver.id) | (Assignment.vehicle_id == vehicle.id),
            )
        ).all()
        for active_assignment in active_assignments:
            active_assignment.ended_at = now
        assignment = Assignment(
            delivery_id=delivery.id,
            driver_id=driver.id,
            vehicle_id=vehicle.id,
            assigned_by_id=delivery.created_by_id,
            started_at=now if status in (
                DeliveryStatus.EN_COURS,
                DeliveryStatus.LIVREE,
                DeliveryStatus.ECHEC,
            ) else None,
            ended_at=now if status in (
                DeliveryStatus.LIVREE,
                DeliveryStatus.ECHEC,
                DeliveryStatus.ANNULEE,
            ) else None,
        )
        db_session.add(assignment)
        db_session.commit()
        return SimpleNamespace(
            delivery=delivery, driver=driver, vehicle=vehicle, assignment=assignment
        )

    return _create


@pytest.fixture(autouse=True)
def _isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", str(tmp_path / "storage"))


@pytest.fixture
def create_location(db_session):
    def _create(
        driver, delivery=None, latitude=5.3200, longitude=-4.0100,
        accuracy_m=10.0, recorded_at=None,
    ):
        location = GPSLocation(
            driver_id=driver.id,
            delivery_id=delivery.id if delivery else None,
            client_event_id=uuid.uuid4(),
            latitude=latitude,
            longitude=longitude,
            accuracy_m=accuracy_m,
            recorded_at=recorded_at or datetime.now(UTC),
        )
        db_session.add(location)
        db_session.commit()
        return location

    return _create


@pytest.fixture
def client(db_session):
    def override_get_session():
        with Session(test_engine) as session:
            yield session

    def override_session_factory():
        return lambda: Session(test_engine)

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_session_factory] = override_session_factory
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def create_notification(db_session):
    def _create(
        user,
        notification_type=NotificationType.MISSION_ASSIGNED,
        titre="Titre",
        message="Message",
        delivery=None,
        read=False,
        created_at=None,
        dedupe_key=None,
    ):
        notification = Notification(
            user_id=user.id,
            type=notification_type,
            titre=titre,
            message=message,
            delivery_id=delivery.id if delivery else None,
            dedupe_key=dedupe_key,
            read_at=datetime.now(UTC) if read else None,
            created_at=created_at or datetime.now(UTC),
        )
        db_session.add(notification)
        db_session.commit()
        return notification

    return _create