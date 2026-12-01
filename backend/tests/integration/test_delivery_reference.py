from concurrent.futures import ThreadPoolExecutor
from csv import reader
from importlib import import_module
from io import StringIO
from threading import Barrier

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models.delivery import Delivery
from app.schemas.delivery import DeliveryCreate
from app.services import delivery_service
from tests.conftest import test_engine


def delivery_values(seed):
    return {
        "customer_id": seed.customer_id,
        "pickup_address_id": seed.pickup_address_id,
        "destination_address_id": seed.destination_address_id,
        "date_souhaitee": seed.date_souhaitee,
    }


def add_deliveries(session, seed, ids):
    deliveries = [Delivery(id=number, created_by_id=seed.created_by_id, **delivery_values(seed))
                  for number in ids]
    session.add_all(deliveries)
    session.flush()
    return deliveries


def install_legacy_reference(session):
    session.execute(text("ALTER TABLE public.deliveries DROP COLUMN reference RESTRICT"))
    session.execute(text("""
        ALTER TABLE public.deliveries ADD COLUMN reference varchar(20)
        GENERATED ALWAYS AS ('LIV-' || lpad(id::text, 6, '0')) STORED NOT NULL
    """))
    session.execute(text("ALTER TABLE public.deliveries ADD CONSTRAINT deliveries_reference_key UNIQUE (reference)"))


def upgrade_reference(session):
    migration = import_module("migrations.versions.f4b2c9e71a06_expand_delivery_reference")
    with Operations.context(MigrationContext.configure(session.connection())):
        migration.upgrade()


def test_reference_is_generated_by_the_database(db_session, create_delivery):
    first = create_delivery()
    second = create_delivery()
    db_session.refresh(first)
    db_session.refresh(second)

    assert first.reference == f"LIV-{first.id:06d}"
    assert second.reference == f"LIV-{second.id:06d}"
    assert first.reference != second.reference


def test_search_and_export_distinguish_references_at_the_width_boundary(
    client, manager_headers, db_session, create_delivery,
):
    seed = create_delivery()
    ids = [100000, 999998, 999999, 1000000, 1000001, 2147483647]
    rows = add_deliveries(db_session, seed, ids)
    references = {row.reference for row in rows}
    assert references == {f"LIV-{number:06d}" for number in ids}
    assert max(map(len, references)) == 14
    db_session.commit()

    response = client.get("/api/v1/deliveries", params={"q": "LIV-1000001"}, headers=manager_headers)
    assert response.status_code == 200
    assert [row["reference"] for row in response.json()["items"]] == ["LIV-1000001"]
    response = client.get("/api/v1/reports/deliveries/export", params={"format": "csv", "delimiter": "comma"},
                          headers=manager_headers)
    assert response.status_code == 200
    assert references <= {row[0] for row in reader(StringIO(response.text.lstrip("\ufeff")))}


def test_concurrent_creations_use_distinct_sequence_values(create_delivery):
    seed = create_delivery()
    payload = DeliveryCreate(**delivery_values(seed))
    actor_id = seed.created_by_id
    both_ready = Barrier(2, timeout=10)

    def create():
        with Session(test_engine) as session:
            backend_pid = session.scalar(text("SELECT pg_backend_pid()"))
            both_ready.wait()
            delivery = delivery_service.create_delivery(session, payload, actor_id)
            return backend_pid, delivery.id, delivery.reference

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(create)
        second = pool.submit(create)
        left, right = first.result(timeout=15), second.result(timeout=15)
    assert left[0] != right[0]
    assert left[1] != right[1]
    with Session(test_engine) as session:
        stored = dict(session.execute(select(Delivery.id, Delivery.reference)
                                      .where(Delivery.id.in_([left[1], right[1]]))).all())
    assert stored == {number: f"LIV-{number:06d}" for _, number, _ in (left, right)}


def test_reference_migration_preserves_existing_rows_and_sequence(db_session, create_delivery):
    seed = create_delivery()
    install_legacy_reference(db_session)
    add_deliveries(db_session, seed, [999998, 999999])
    refs = select(Delivery.id, Delivery.reference).order_by(Delivery.id)
    before = db_session.execute(refs).all()
    sequence = text("SELECT 'public.deliveries_id_seq'::regclass::oid, last_value, is_called "
                    "FROM public.deliveries_id_seq")
    sequence_before = db_session.execute(sequence).one()

    upgrade_reference(db_session)

    assert db_session.execute(refs).all() == before
    assert db_session.execute(sequence).one() == sequence_before
    new = add_deliveries(db_session, seed, [1000000, 1000001])
    assert [row.reference for row in new] == ["LIV-1000000", "LIV-1000001"]


def test_reference_migration_rejects_a_truncated_historical_reference(db_session, create_delivery):
    seed = create_delivery()
    install_legacy_reference(db_session)
    add_deliveries(db_session, seed, [1000000])
    with pytest.raises(DBAPIError, match="would change an existing delivery reference"):
        with db_session.begin_nested():
            upgrade_reference(db_session)
    assert db_session.scalar(select(Delivery.reference).where(Delivery.id == 1000000)) == "LIV-100000"


@pytest.mark.parametrize("dependent_ddl", [
    "CREATE INDEX uc06_reference_index ON public.deliveries (reference)",
    "CREATE VIEW public.uc06_reference_view AS SELECT reference FROM public.deliveries",
    "CREATE TABLE public.uc06_reference_check (reference varchar(20) REFERENCES public.deliveries(reference))",
])
def test_reference_migration_rejects_unexpected_dependencies(db_session, create_delivery, dependent_ddl):
    seed = create_delivery()
    original = seed.reference
    install_legacy_reference(db_session)
    db_session.execute(text(dependent_ddl))
    with pytest.raises(DBAPIError, match="Unexpected dependency on delivery reference"):
        with db_session.begin_nested():
            upgrade_reference(db_session)
    assert db_session.scalar(select(Delivery.reference).where(Delivery.id == seed.id)) == original
