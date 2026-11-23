from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.permissions import RoleCode
from app.models import Notification
from app.models.enums import DeliveryStatus, NotificationType
from app.services import notification_service


def count_for(db_session, user, notification_type=NotificationType.DELIVERY_LATE):
    return db_session.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == user.id, Notification.type == notification_type
        )
    )


def test_late_deliveries_are_signaled_once_to_active_staff(db_session, create_user, create_delivery):
    admin = create_user(email="admin@example.com", role_code=RoleCode.ADMIN)
    manager = create_user(email="manager@example.com", role_code=RoleCode.MANAGER)
    inactive = create_user(email="old@example.com", role_code=RoleCode.MANAGER, is_active=False)
    driver = create_user(email="driver@example.com", role_code=RoleCode.DRIVER)
    now = datetime.now(UTC)
    hour_ago = now - timedelta(hours=1)

    # En retard : non terminées, heure souhaitée dépassée de plus de 15 minutes.
    for status in (DeliveryStatus.EN_ATTENTE, DeliveryStatus.AFFECTEE, DeliveryStatus.EN_COURS):
        create_delivery(status=status, date_souhaitee=hour_ago)
    # Pas en retard : dans le futur, dans la marge, ou terminées.
    create_delivery(date_souhaitee=now + timedelta(hours=1))
    create_delivery(date_souhaitee=now - timedelta(minutes=5))
    for status in (DeliveryStatus.LIVREE, DeliveryStatus.ECHEC, DeliveryStatus.ANNULEE):
        create_delivery(status=status, date_souhaitee=hour_ago)

    assert notification_service.detect_late_deliveries(db_session) == 3
    assert count_for(db_session, admin) == 3
    assert count_for(db_session, manager) == 3
    assert count_for(db_session, inactive) == 0  # compte inactif
    assert count_for(db_session, driver) == 0  # ce n'est pas du personnel

    # Idempotent : un second passage ne crée rien.
    assert notification_service.detect_late_deliveries(db_session) == 0
    assert count_for(db_session, manager) == 3


def test_a_late_notification_contains_only_the_reference(db_session, create_user, create_delivery):
    manager = create_user(email="manager@example.com", role_code=RoleCode.MANAGER)
    delivery = create_delivery(date_souhaitee=datetime.now(UTC) - timedelta(hours=1))
    notification_service.detect_late_deliveries(db_session)

    notification = db_session.scalars(
        select(Notification).where(Notification.user_id == manager.id)
    ).one()
    assert notification.delivery_id == delivery.id
    assert delivery.reference in notification.message
    for forbidden in ("Awa", "Traoré", "Riviera", "Yopougon"):
        assert forbidden not in notification.titre + notification.message


def test_the_late_threshold_is_configurable(db_session, create_user, create_delivery, monkeypatch):
    create_user(email="manager@example.com", role_code=RoleCode.MANAGER)
    create_delivery(date_souhaitee=datetime.now(UTC) - timedelta(minutes=5))
    assert notification_service.detect_late_deliveries(db_session) == 0

    monkeypatch.setattr(get_settings(), "late_after_minutes", 1)
    assert notification_service.detect_late_deliveries(db_session) == 1


def test_a_rescheduled_delivery_is_signaled_again(db_session, create_user, create_delivery):
    manager = create_user(email="manager@example.com", role_code=RoleCode.MANAGER)
    now = datetime.now(UTC)
    delivery = create_delivery(date_souhaitee=now - timedelta(hours=2))
    assert notification_service.detect_late_deliveries(db_session) == 1

    delivery.date_souhaitee = now - timedelta(hours=1)  # replanifiée, mais déjà en retard
    db_session.commit()
    assert notification_service.detect_late_deliveries(db_session) == 1
    assert count_for(db_session, manager) == 2


def test_purge_removes_only_expired_notifications(db_session, create_user, create_notification):
    user = create_user()
    now = datetime.now(UTC)
    create_notification(user, created_at=now - timedelta(days=91))
    keep = create_notification(user, created_at=now - timedelta(days=89))

    assert notification_service.purge_expired(db_session) == 1
    assert db_session.scalars(select(Notification.id)).all() == [keep.id]