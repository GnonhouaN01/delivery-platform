import itertools
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.models.delivery_status_history import DeliveryStatusHistory
from app.models.enums import DeliveryStatus
from app.services.delivery_workflow import can_transition, change_status, is_editable

S = DeliveryStatus

# Tableau du cahier des charges, section 6.1
EXPECTED = {
    (S.EN_ATTENTE, S.AFFECTEE),
    (S.EN_ATTENTE, S.ANNULEE),
    (S.AFFECTEE, S.EN_COURS),
    (S.AFFECTEE, S.EN_ATTENTE),
    (S.AFFECTEE, S.ANNULEE),
    (S.EN_COURS, S.LIVREE),
    (S.EN_COURS, S.ECHEC),
}


@pytest.mark.parametrize("current, new", list(itertools.product(S, S)))
def test_transition_table_matches_specification(current, new):
    assert can_transition(current, new) == ((current, new) in EXPECTED)


@pytest.mark.parametrize(
    "delivery_status, editable",
    [
        (S.EN_ATTENTE, True),
        (S.AFFECTEE, True),
        (S.EN_COURS, False),
        (S.LIVREE, False),
        (S.ECHEC, False),
        (S.ANNULEE, False),
    ],
)
def test_editable_statuses(delivery_status, editable):
    assert is_editable(delivery_status) is editable


def test_change_status_records_history():
    session = MagicMock()
    delivery = SimpleNamespace(id=7, status=S.EN_ATTENTE)
    change_status(session, delivery, S.AFFECTEE, actor_id=3)

    assert delivery.status == S.AFFECTEE
    entry = session.add.call_args.args[0]
    assert isinstance(entry, DeliveryStatusHistory)
    assert (entry.delivery_id, entry.old_status, entry.new_status, entry.changed_by_id) == (
        7, S.EN_ATTENTE, S.AFFECTEE, 3,
    )


def test_forbidden_transition_raises_409():
    delivery = SimpleNamespace(id=7, status=S.LIVREE)
    with pytest.raises(HTTPException) as error:
        change_status(MagicMock(), delivery, S.EN_COURS, actor_id=1)
    assert error.value.status_code == 409
    assert delivery.status == S.LIVREE


@pytest.mark.parametrize("motif", [None, "", "   "])
def test_cancellation_requires_a_reason(motif):
    delivery = SimpleNamespace(id=7, status=S.EN_ATTENTE)
    with pytest.raises(HTTPException) as error:
        change_status(MagicMock(), delivery, S.ANNULEE, actor_id=1, motif=motif)
    assert error.value.status_code == 422
    assert delivery.status == S.EN_ATTENTE