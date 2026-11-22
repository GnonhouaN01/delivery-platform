import threading
from datetime import UTC, datetime


class TicketStore:
    """Mémorise les tickets déjà utilisés pour qu'un ticket ne serve qu'une fois.

    En mémoire d'un seul processus, comme le reste du temps réel.
    """

    def __init__(self) -> None:
        self._used: dict[str, datetime] = {}
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._used)

    def consume(self, jti: str, expires_at: datetime) -> bool:
        """True au premier usage, False si ce ticket a déjà servi."""
        now = datetime.now(UTC)
        with self._lock:
            # Un ticket expiré est de toute façon refusé : inutile de le garder.
            self._used = {key: expiry for key, expiry in self._used.items() if expiry > now}
            if jti in self._used:
                return False
            self._used[jti] = expires_at
            return True


ticket_store = TicketStore()