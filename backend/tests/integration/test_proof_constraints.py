import pytest
from sqlalchemy.exc import IntegrityError

from app.models import DeliveryProof
from app.models.enums import ProofType


def test_name_proof_requires_a_recipient_name(db_session, create_delivery):
    delivery = create_delivery()
    db_session.add(
        DeliveryProof(
            delivery_id=delivery.id,
            type=ProofType.RECIPIENT_NAME,
            recipient_name=None,
            created_by_id=delivery.created_by_id,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()