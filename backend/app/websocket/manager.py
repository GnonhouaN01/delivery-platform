import asyncio
import logging
from dataclasses import dataclass

from fastapi import WebSocket

logger = logging.getLogger(__name__)

SEND_TIMEOUT_SECONDS = 5


@dataclass(frozen=True)
class _Client:
    user_id: int
    lock: asyncio.Lock  # sérialise les envois d'une connexion et fixe l'ordre des messages


class FleetHub:
    """Connexions WebSocket du personnel et diffusion des événements de la flotte.

    Limite connue : tout est en mémoire d'UN SEUL processus. Avec plusieurs workers,
    il faudra un relais partagé (par exemple Redis pub/sub).
    """

    def __init__(self) -> None:
        self._clients: dict[WebSocket, _Client] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def connection_count(self) -> int:
        return len(self._clients)

    @property
    def has_subscribers(self) -> bool:
        return bool(self._clients)

    def connections_for(self, user_id: int) -> int:
        return sum(1 for client in list(self._clients.values()) if client.user_id == user_id)

    def register(self, websocket: WebSocket, user_id: int, lock: asyncio.Lock) -> None:
        self._loop = asyncio.get_running_loop()
        self._clients[websocket] = _Client(user_id, lock)

    def unregister(self, websocket: WebSocket) -> None:
        self._clients.pop(websocket, None)

    def clear(self) -> None:
        """Oublie toutes les connexions (utile aux tests)."""
        self._clients.clear()

    async def _send(self, websocket: WebSocket, client: _Client, message: dict) -> None:
        try:
            async with client.lock:
                await asyncio.wait_for(websocket.send_json(message), timeout=SEND_TIMEOUT_SECONDS)
        except Exception:
            # Client cassé ou trop lent : on l'oublie sans bloquer les autres.
            self.unregister(websocket)
            logger.info("ws_client_dropped user_id=%s", client.user_id)
            try:
                await websocket.close(code=1011)
            except Exception:
                pass

    async def broadcast(self, message: dict) -> None:
        await asyncio.gather(
            *(self._send(ws, client, message) for ws, client in list(self._clients.items()))
        )

    def publish(self, message: dict) -> None:
        """Diffuse depuis du code synchrone (thread de travail). Sans effet sans abonné."""
        loop = self._loop
        if loop is None or not self._clients:
            return
        coroutine = self.broadcast(message)
        try:
            future = asyncio.run_coroutine_threadsafe(coroutine, loop)
        except RuntimeError:  # boucle d'événements fermée
            coroutine.close()
            return
        future.add_done_callback(_log_failure)


def _log_failure(future) -> None:
    if not future.cancelled() and future.exception() is not None:
        logger.warning("ws_broadcast_failed error=%s", type(future.exception()).__name__)


fleet_hub = FleetHub()