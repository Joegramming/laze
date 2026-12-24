import pytest
from aiohttp import WSServerHandshakeError

from agent import server
from agent.server import create_app

ORIGIN = "http://127.0.0.1:8765"
PLAY = {"type": "cmd", "id": "c-1", "action": "play_pause"}


class FakeController:
    def __init__(self):
        self.calls = 0
        self.error = None

    async def play_pause(self):
        self.calls += 1
        if self.error:
            raise self.error


@pytest.fixture(autouse=True)
def dist(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("Laze")
    monkeypatch.setattr(server, "DIST", tmp_path)


@pytest.fixture
def controller():
    return FakeController()


@pytest.fixture
async def client(aiohttp_client, controller):
    return await aiohttp_client(create_app(controller))


async def test_serves_page(client):
    response = await client.get("/")
    assert response.status == 200
    assert "Laze" in await response.text()


async def test_play_pause(client, controller):
    async with client.ws_connect("/ws", origin=ORIGIN) as ws:
        await ws.send_json(PLAY)
        assert await ws.receive_json(timeout=2) == {"type": "ack", "id": "c-1"}
    assert controller.calls == 1


@pytest.mark.parametrize("origin", [
    None, "null", "https://evil.example", "http://evil.example:8765",
    "https://127.0.0.1:8765", "http://127.0.0.1:9999", "http://127.0.0.1:8765.evil.example",
])
async def test_refuses_other_origins(client, origin):
    with pytest.raises(WSServerHandshakeError) as exc:
        await client.ws_connect("/ws", origin=origin)
    assert exc.value.status == 403


async def test_origin_matching_a_forged_host_is_refused(client):
    with pytest.raises(WSServerHandshakeError) as exc:
        await client.ws_connect("/ws", origin="http://evil.example:8765",
                                headers={"Host": "evil.example:8765"})
    assert exc.value.status == 403


async def test_bad_messages_do_nothing_and_connection_survives(client, controller):
    async with client.ws_connect("/ws", origin=ORIGIN) as ws:
        await ws.send_json(PLAY | {"action": "shutdown"})
        assert (await ws.receive_json(timeout=2))["code"] == "invalid"
        await ws.send_bytes(b"play_pause")
        assert (await ws.receive_json(timeout=2))["code"] == "invalid"
        assert controller.calls == 0
        await ws.send_json(PLAY)
        assert (await ws.receive_json(timeout=2))["type"] == "ack"


async def test_controller_failure_is_reported(client, controller):
    controller.error = OSError("private detail")
    async with client.ws_connect("/ws", origin=ORIGIN) as ws:
        await ws.send_json(PLAY)
        reply = await ws.receive_json(timeout=2)
    assert reply["code"] == "failed"
    assert "private detail" not in str(reply)


async def test_lan_origin_is_allowed_only_when_opened_to_the_network(aiohttp_client, client, controller):
    lan = "http://10.0.0.5:8765"
    with pytest.raises(WSServerHandshakeError):
        await client.ws_connect("/ws", origin=lan)
    opened = await aiohttp_client(create_app(controller, "10.0.0.5", "10.0.0.9"))
    async with opened.ws_connect("/ws", origin=lan) as ws:
        await ws.send_json(PLAY)
        assert (await ws.receive_json(timeout=2))["type"] == "ack"


@pytest.mark.parametrize("path", ["/", "/ws", "/assets/x.js", "/missing"])
async def test_other_devices_are_refused_everywhere(aiohttp_client, controller, path):
    app = create_app(controller, "10.0.0.5", "10.0.0.9")
    # The test connects from 127.0.0.1, so take that off the list to be a stranger.
    app[server.DEVICES] = frozenset({"10.0.0.9"})
    client = await aiohttp_client(app)
    response = await client.get(path, headers={"Origin": ORIGIN, "X-Forwarded-For": "10.0.0.9"})
    assert response.status == 403
    assert controller.calls == 0
