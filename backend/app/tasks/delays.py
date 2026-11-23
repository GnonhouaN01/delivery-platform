import asyncio
import logging

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import engine
from app.services import notification_service

logger = logging.getLogger(__name__)


def _check_once() -> None:
    with Session(engine) as session:
        notification_service.detect_late_deliveries(session)


async def run_delay_checks(interval_seconds: float) -> None:
    """Détecte périodiquement les livraisons en retard. Une erreur n'arrête jamais la boucle."""
    while True:
        try:
            await run_in_threadpool(_check_once)
        except Exception:
            logger.exception("delay_check_failed")
        await asyncio.sleep(interval_seconds)