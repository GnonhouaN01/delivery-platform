import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Query, WebSocket, WebSocketException, status
from starlette.concurrency import run_in_threadpool
from starlette.websockets import WebSocketDisconnect

from app.api.deps import SessionFactoryDep, StaffDep
from app.core.config import get_settings
from app.core.permissions import RoleCode
from app.core.security import create_ws_ticket, decode_ws_ticket
from app.repositories import user_repository
from app.schemas.location import FleetLocationParams
from app.schemas.realtime import WsTicketRead
from app.services import location_service
from app.websocket.manager import fleet_hub
from app.websocket.messages import snapshot_message
from app.websocket.tickets import ticket_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ws", tags=["realtime"])

STAFF_ROLES = {RoleCode.ADMIN.value, RoleCode.MANAGER.value}


@router.post("/ticket")
def create_ticket(staff: StaffDep) -> WsTicketRead:
    """Ticket de connexion WebSocket : court et à usage unique (OWASP)."""
    return WsTicketRead(
        ticket=create_ws_ticket(str(staff.id)),
        expires_in=get_settings().ws_ticket_ttl_seconds,
    )


def _staff_user_id(session_factory, user_id: int) -> int | None:
    """L'identifiant si l'utilisateur existe, est actif et fait partie du personnel."""
    with session_factory() as session:
        user = user_repository.get_by_id(session, user_id)
        if user is None or not user.is_active or user.role.code not in STAFF_ROLES:
            return None
        return user.id


def _authenticate(session_factory, ticket: str | None) -> int | None:
    if not ticket:
        return None
    claims = decode_ws_ticket(ticket)
    if claims is None or not claims.subject.isdigit():
        return None
    # Usage unique : un ticket déjà utilisé est refusé.
    if not ticket_store.consume(claims.jti, claims.expires_at):
        return None
    return _staff_user_id(session_factory, int(claims.subject))


def _build_snapshot(session_factory) -> dict:
    with session_factory() as session:
        return snapshot_message(location_service.fleet_locations(session, FleetLocationParams()))


async def _serve(websocket: WebSocket, session_factory, user_id: int) -> None:
    settings = get_settings()
    loop = asyncio.get_running_loop()
    deadline = loop.time() + settings.ws_max_connection_seconds
    next_check = loop.time() + settings.ws_revalidate_seconds

    while True:
        now = loop.time()
        if now >= deadline:
            await websocket.close(code=4000)  # session expirée : le client reprend un ticket
            return
        if now >= next_check:
            if await run_in_threadpool(_staff_user_id, session_factory, user_id) is None:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return
            next_check = now + settings.ws_revalidate_seconds

        timeout = max(0.0, min(deadline, next_check) - loop.time())
        try:
            message = await asyncio.wait_for(websocket.receive(), timeout=timeout)
        except TimeoutError:
            continue
        if message["type"] == "websocket.disconnect":
            return
        if message.get("text") == "ping":
            await websocket.send_text("pong")
        # Tout le reste (texte quelconque, binaire) est ignoré.


@router.websocket("/fleet")
async def fleet_socket(
    websocket: WebSocket,
    session_factory: SessionFactoryDep,
    ticket: Annotated[str | None, Query()] = None,
) -> None:
    settings = get_settings()
    client_ip = websocket.client.host if websocket.client else None
    origin = websocket.headers.get("origin")

    # Défense contre le détournement entre sites (CSWSH) : liste blanche d'origines.
    allowed = settings.websocket_allowed_origins
    if allowed and origin is not None and origin not in allowed:
        logger.warning("ws_rejected reason=origin ip=%s origin=%r", client_ip, origin)
        raise WebSocketException(code=status.WS_1008_POLICY_VIOLATION)

    user_id = await run_in_threadpool(_authenticate, session_factory, ticket)
    if user_id is None:
        logger.warning("ws_rejected reason=auth ip=%s origin=%r", client_ip, origin)
        raise WebSocketException(code=status.WS_1008_POLICY_VIOLATION)

    if (
        fleet_hub.connection_count >= settings.ws_max_connections
        or fleet_hub.connections_for(user_id) >= settings.ws_max_connections_per_user
    ):
        logger.warning("ws_rejected reason=limit user_id=%s ip=%s", user_id, client_ip)
        raise WebSocketException(code=status.WS_1013_TRY_AGAIN_LATER)

    await websocket.accept()
    lock = asyncio.Lock()
    try:
        # Le verrou fait attendre les événements jusqu'à l'envoi du snapshot : on
        # ne perd rien et le client ne reçoit jamais un événement avant l'état initial.
        async with lock:
            fleet_hub.register(websocket, user_id, lock)
            await websocket.send_json(await run_in_threadpool(_build_snapshot, session_factory))
        logger.info("ws_connected user_id=%s ip=%s origin=%r", user_id, client_ip, origin)
        await _serve(websocket, session_factory, user_id)
    except WebSocketDisconnect:
        pass
    finally:
        fleet_hub.unregister(websocket)
        logger.info("ws_disconnected user_id=%s", user_id)