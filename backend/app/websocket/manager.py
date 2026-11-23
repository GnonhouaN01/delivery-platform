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
    """Connexions WebSocket du personnel et diffusion d'événements.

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

    async def send_to_user(self, user_id: int, message: dict) -> None:
        targets = [(ws, c) for ws, c in list(self._clients.items()) if c.user_id == user_id]
        await asyncio.gather(*(self._send(ws, client, message) for ws, client in targets))

    def _schedule(self, coroutine) -> None:
        """Planifie une coroutine sur la boucle du serveur, depuis un thread de travail."""
        loop = self._loop
        if loop is None:
            coroutine.close()
            return
        try:
            future = asyncio.run_coroutine_threadsafe(coroutine, loop)
        except RuntimeError:  # boucle d'événements fermée
            coroutine.close()
            return
        future.add_done_callback(_log_failure)

    def publish(self, message: dict) -> None:
        """Diffuse à tous les clients connectés. Sans effet sans abonné."""
        if self._clients:
            self._schedule(self.broadcast(message))

    def publish_to_user(self, user_id: int, message: dict) -> None:
        """Envoie aux connexions d'un utilisateur. Sans effet s'il n'est pas connecté."""
        if self.connections_for(user_id):
            self._schedule(self.send_to_user(user_id, message))


def _log_failure(future) -> None:
    if not future.cancelled() and future.exception() is not None:
        logger.warning("ws_broadcast_failed error=%s", type(future.exception()).__name__)


fleet_hub = FleetHub()