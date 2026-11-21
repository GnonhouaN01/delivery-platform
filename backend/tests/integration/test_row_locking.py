import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models import Driver
from app.repositories.locks import lock_row
from tests.conftest import test_engine


def test_lock_row_blocks_concurrent_locking_reads(db_session, create_driver):
    driver_id = create_driver().id

    holder = Session(test_engine)
    competitor = Session(test_engine)
    try:
        lock_row(holder, Driver, driver_id)  # transaction ouverte : le verrou est gardé
        with pytest.raises(DBAPIError):  # nowait : erreur immédiate au lieu d'attendre
            competitor.execute(
                select(Driver.id).where(Driver.id == driver_id).with_for_update(nowait=True)
            )
    finally:
        competitor.rollback()
        competitor.close()
        holder.rollback()
        holder.close()