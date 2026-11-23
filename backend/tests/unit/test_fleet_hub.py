import asyncio

from app.websocket.manager import FleetHub


class FakeSocket:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.sent = []
        self.closed = False

    async def send_json(self, message):
        if self.fail:
            raise RuntimeError("connection lost")
        self.sent.append(message)

    async def close(self, code: int = 1000):
        self.closed = True


def test_broadcast_reaches_every_client_and_drops_broken_ones():
    hub = FleetHub()
    good, broken = FakeSocket(), FakeSocket(fail=True)

    async def scenario():
        hub.register(good, 1, asyncio.Lock())
        hub.register(broken, 2, asyncio.Lock())
        await hub.broadcast({"type": "x"})

    asyncio.run(scenario())
    assert good.sent == [{"type": "x"}]
    assert hub.connection_count == 1
    assert broken.closed


def test_connections_are_counted_per_user():
    hub = FleetHub()

    async def scenario():
        for user_id in (1, 1, 2):
            hub.register(FakeSocket(), user_id, asyncio.Lock())

    asyncio.run(scenario())
    assert (hub.connections_for(1), hub.connections_for(2), hub.connections_for(3)) == (2, 1, 0)


def test_publish_without_subscribers_does_nothing():
    FleetHub().publish({"type": "x"})  # aucune erreur


def test_send_to_user_only_reaches_that_users_connections():
    hub = FleetHub()
    mine, other = FakeSocket(), FakeSocket()

    async def scenario():
        hub.register(mine, 1, asyncio.Lock())
        hub.register(other, 2, asyncio.Lock())
        await hub.send_to_user(1, {"type": "notification"})

    asyncio.run(scenario())
    assert mine.sent == [{"type": "notification"}]
    assert other.sent == []


def test_publish_to_a_user_who_is_not_connected_does_nothing():
    FleetHub().publish_to_user(1, {"type": "notification"})  # aucune erreur