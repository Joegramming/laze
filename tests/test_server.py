import asyncio
import json
import time

import pytest
from aiohttp import WSMsgType, WSServerHandshakeError, web

from agent import server
from agent.controllers import ActionFailed
from agent.pairing import Pairing
from agent.server import PAIRING, create_app, remove_phone

HOST = "10.0.0.5"
ORIGIN = f"http://{HOST}:8765"
PHONE_ADDRESS = "10.0.0.7"
PLAY = {"type": "cmd", "id": "c-1", "action": "play_pause", "sent": time.time() + 60}
ACK = {"type": "ack", "id": "c-1"}


class FakeController:
    def __init__(self):
        self.calls = 0
        self.error = None
        self.gate = None
        self.confirmation = None
        self.volume = 30

    def state(self):
        return {"volume": self.volume}

    def set(self, volume):
        self.volume = volume
        self.on_change()

    async def set_volume(self, value):
        self.set(value)

    async def play_pause(self):
        self.calls += 1
        if self.gate:
            await self.gate.wait()
        if self.error:
            raise self.error
        return self.confirmation


@pytest.fixture(autouse=True)
def dist(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("Laze")
    monkeypatch.setattr(server, "DIST", tmp_path)
    monkeypatch.setattr(server, "AUTH_TIMEOUT_S", 0.2)


@pytest.fixture
def controller():
    return FakeController()


@pytest.fixture
def pairing(tmp_path):
    return Pairing(tmp_path / "devices.json")


@pytest.fixture
async def client(aiohttp_client, controller, pairing):
    return await aiohttp_client(create_app(controller, pairing, HOST))


def pair_directly(pairing):
    return pairing.redeem(pairing.new_code())


async def connect(client, token):
    ws = await client.ws_connect("/ws", origin=ORIGIN)
    await ws.send_json({"type": "auth", "token": token})
    hello = await ws.receive_json(timeout=2)
    assert hello["type"] == "hello" and abs(hello["time"] - time.time()) < 1
    assert (await ws.receive_json(timeout=2))["type"] == "state"
    return ws


async def assert_closed_silently(ws, code):
    msg = await ws.receive(timeout=2)
    assert (msg.type, ws.close_code) == (WSMsgType.CLOSE, code)


async def request_pairing(client, code, origin=ORIGIN):
    return await client.post("/api/pair", json={"code": code}, headers={"Origin": origin})


# --- paired phones

async def test_scan_then_control(client, controller, pairing):
    response = await request_pairing(client, pairing.new_code())
    ws = await connect(client, (await response.json())["token"])
    await ws.send_json(PLAY)
    assert await ws.receive_json(timeout=2) == ACK
    assert controller.calls == 1


async def test_phone_stays_paired_after_restart(aiohttp_client, controller, pairing):
    _, token = pair_directly(pairing)
    restarted = await aiohttp_client(create_app(controller, Pairing(pairing.path), HOST))
    await connect(restarted, token)


async def test_bad_messages_do_nothing_and_connection_survives(client, controller, pairing):
    ws = await connect(client, pair_directly(pairing)[1])
    await ws.send_json(PLAY | {"action": "shutdown"})
    assert (await ws.receive_json(timeout=2))["code"] == "invalid"
    await ws.send_bytes(b"play_pause")
    assert (await ws.receive_json(timeout=2))["code"] == "invalid"
    assert controller.calls == 0
    await ws.send_json(PLAY)
    assert await ws.receive_json(timeout=2) == ACK


async def test_controller_failure_is_reported(client, controller, pairing):
    controller.error = OSError("private detail")
    ws = await connect(client, pair_directly(pairing)[1])
    await ws.send_json(PLAY)
    reply = await ws.receive_json(timeout=2)
    assert reply["code"] == "failed"
    assert "private detail" not in str(reply)


async def test_ping_is_answered_with_the_laptops_clock(client, pairing):
    ws = await connect(client, pair_directly(pairing)[1])
    await ws.send_json({"type": "ping"})
    pong = await ws.receive_json(timeout=2)
    assert pong["type"] == "pong" and abs(pong["time"] - time.time()) < 1


@pytest.mark.parametrize("age", [2.1, 3600, float("inf"), float("nan")])
async def test_a_late_tap_is_refused(client, controller, pairing, age):
    ws = await connect(client, pair_directly(pairing)[1])
    await ws.send_json(PLAY | {"sent": time.time() - age})
    reply = await ws.receive_json(timeout=2)
    assert (reply["id"], reply["code"], controller.calls) == ("c-1", "failed", 0)
    assert "too late" in reply["message"]
    await ws.send_json(PLAY | {"sent": time.time() - 0.5})
    assert await ws.receive_json(timeout=2) == ACK


async def test_a_tap_that_waited_too_long_behind_another_is_refused(
        client, controller, pairing, monkeypatch):
    monkeypatch.setattr(server, "TOO_LATE_S", 0.05)
    controller.gate = asyncio.Event()
    ws = await connect(client, pair_directly(pairing)[1])
    for _ in range(2):
        await ws.send_json(PLAY | {"sent": time.time()})
    await asyncio.sleep(0.1)
    controller.gate.set()
    assert await ws.receive_json(timeout=2) == ACK
    assert "too late" in (await ws.receive_json(timeout=2))["message"]
    assert controller.calls == 1


async def test_action_message_reaches_the_phone(client, controller, pairing):
    controller.error = ActionFailed("No player found")
    ws = await connect(client, pair_directly(pairing)[1])
    await ws.send_json(PLAY)
    assert (await ws.receive_json(timeout=2))["message"] == "No player found"


async def test_changes_reach_every_phone_and_repeats_are_not_sent(client, controller, pairing):
    phones = [await connect(client, pair_directly(pairing)[1]) for _ in range(2)]
    await phones[0].send_json(PLAY | {"action": "set_volume", "value": 20})
    replies = [await phones[0].receive_json(timeout=2) for _ in range(2)]
    assert ACK in replies and {"type": "state", "volume": 20} in replies
    assert await phones[1].receive_json(timeout=2) == {"type": "state", "volume": 20}
    controller.set(20)
    await asyncio.sleep(0.05)
    controller.set(10)
    assert await phones[1].receive_json(timeout=2) == {"type": "state", "volume": 10}


async def test_late_failure_is_reported_and_does_not_block_other_commands(client, controller, pairing):
    gate = asyncio.Event()

    async def nothing_changed():
        await gate.wait()
        raise ActionFailed("nothing changed")

    controller.confirmation = nothing_changed()
    ws = await connect(client, pair_directly(pairing)[1])
    await ws.send_json(PLAY)
    assert await ws.receive_json(timeout=2) == ACK
    await ws.send_json(PLAY | {"id": "c-2", "action": "set_volume", "value": 30})
    assert await ws.receive_json(timeout=2) in (ACK | {"id": "c-2"}, {"type": "state", "volume": 30})
    gate.set()
    reply = await ws.receive_json(timeout=2)
    assert (reply["id"], reply["message"]) == ("c-1", "nothing changed")


# --- unpaired devices

@pytest.mark.parametrize("address", ["127.0.0.1", PHONE_ADDRESS])
async def test_no_token_is_closed_in_time_with_no_message(client, controller, pairing, monkeypatch, address):
    monkeypatch.setattr(web.BaseRequest, "remote", address)
    pair_directly(pairing)
    ws = await client.ws_connect("/ws", origin=ORIGIN)
    await assert_closed_silently(ws, server.CLOSE_NO_TOKEN)
    assert controller.calls == 0


@pytest.mark.parametrize("address", ["127.0.0.1", PHONE_ADDRESS])
@pytest.mark.parametrize("first", [
    json.dumps(PLAY), '{"type":"auth","token":"wrong"}', '{"type":"auth","token":""}',
    '{"type":"auth","token":null}', '{"type":"hello"}', "junk", '{"type":"ping"}', '{"type":"auth","token":"\\ud800"}',
])
async def test_wrong_first_message_is_refused(client, controller, pairing, monkeypatch, address, first):
    monkeypatch.setattr(web.BaseRequest, "remote", address)
    pair_directly(pairing)
    ws = await client.ws_connect("/ws", origin=ORIGIN)
    await ws.send_str(first)
    await ws.send_json(PLAY)
    await assert_closed_silently(ws, server.CLOSE_NOT_PAIRED)
    assert controller.calls == 0


async def test_stored_hash_is_not_a_token(client, controller, pairing):
    phone, _ = pair_directly(pairing)
    ws = await client.ws_connect("/ws", origin=ORIGIN)
    await ws.send_json({"type": "auth", "token": phone.token_hash})
    await assert_closed_silently(ws, server.CLOSE_NOT_PAIRED)


async def test_pings_do_not_extend_the_time_limit(client):
    ws = await client.ws_connect("/ws", origin=ORIGIN, autoping=False)

    async def keep_pinging():
        while not ws.closed:
            await ws.ping()
            await asyncio.sleep(0.05)

    pinging = asyncio.create_task(keep_pinging())
    async with asyncio.timeout(1):
        while (msg := await ws.receive()).type is WSMsgType.PONG:
            pass
    pinging.cancel()
    assert (msg.type, ws.close_code) == (WSMsgType.CLOSE, server.CLOSE_NO_TOKEN)


async def test_changes_are_not_sent_to_an_unpaired_device(client, controller):
    ws = await client.ws_connect("/ws", origin=ORIGIN)
    controller.set(77)
    await assert_closed_silently(ws, server.CLOSE_NO_TOKEN)


async def test_public_addresses_are_refused(client, monkeypatch):
    monkeypatch.setattr(web.BaseRequest, "remote", "8.8.8.8")
    assert (await client.get("/")).status == 403


@pytest.mark.parametrize("origin", [
    None, "null", "https://evil.example", "http://evil.example:8765",
    f"https://{HOST}:8765", f"http://{HOST}:9999", f"{ORIGIN}.evil.example",
])
async def test_other_websites_cannot_connect_or_pair(client, pairing, origin):
    code = pairing.new_code()
    headers = {"Host": "evil.example:8765"} | ({"Origin": origin} if origin else {})
    with pytest.raises(WSServerHandshakeError) as exc:
        await client.ws_connect("/ws", headers=headers)
    assert exc.value.status == 403
    assert (await client.post("/api/pair", json={"code": code}, headers=headers)).status == 403
    assert pairing.phones == []


# --- pairing codes

async def test_same_code_at_once_pairs_only_one(client, pairing):
    code = pairing.new_code()
    responses = await asyncio.gather(*(request_pairing(client, code) for _ in range(5)))
    assert sorted(r.status for r in responses) == [200, 403, 403, 403, 403]
    assert len(pairing.phones) == 1


async def test_oversized_or_malformed_pairing_request(client, pairing):
    pairing.new_code()
    assert (await request_pairing(client, "x" * 5000)).status == 413
    assert (await request_pairing(client, ["x"])).status == 400


@pytest.mark.parametrize("start", ["POST /api/pair", "GET /", "GET /ws"])
@pytest.mark.parametrize("headers, body", [
    ("Content-Length: 500", b"{"),
    ("Transfer-Encoding: chunked", b"nonsense\r\n"),
    ("Content-Encoding: deflate\r\nContent-Length: 8", b"nonsense"),
])
async def test_a_broken_request_does_not_fill_the_log(client, caplog, start, headers, body):
    reader, writer = await asyncio.open_connection(client.host, client.port)
    writer.write(f"{start} HTTP/1.1\r\nHost: x\r\nOrigin: {ORIGIN}\r\n{headers}\r\n\r\n".encode() + body)
    await writer.drain()
    await asyncio.sleep(0.1)
    writer.close()
    await asyncio.sleep(0.1)
    assert not caplog.records
    assert (await client.get("/")).status == 200


async def test_a_pairing_request_that_never_ends_is_refused_in_time(client, monkeypatch):
    monkeypatch.setattr(server, "REQUEST_LIMIT_S", 0.1)
    reader, writer = await asyncio.open_connection(client.host, client.port)
    writer.write(f"POST /api/pair HTTP/1.1\r\nHost: x\r\nOrigin: {ORIGIN}\r\nContent-Length: 500\r\n\r\n{{".encode())
    assert (await asyncio.wait_for(reader.read(12), 2)) == b"HTTP/1.1 408"
    writer.close()


# --- removing a phone

async def test_removed_phone_is_cut_off_and_others_stay(client, controller, pairing):
    phone, token = pair_directly(pairing)
    _, other_token = pair_directly(pairing)
    ws, other = await connect(client, token), await connect(client, other_token)
    assert await remove_phone(client.app, phone.number)
    await assert_closed_silently(ws, server.CLOSE_NOT_PAIRED)

    again = await client.ws_connect("/ws", origin=ORIGIN)
    await again.send_json({"type": "auth", "token": token})
    await assert_closed_silently(again, server.CLOSE_NOT_PAIRED)

    await other.send_json(PLAY)
    assert await other.receive_json(timeout=2) == ACK
    assert controller.calls == 1


async def test_waiting_commands_from_a_removed_phone_are_ignored(client, controller, pairing):
    controller.gate = asyncio.Event()
    phone, token = pair_directly(pairing)
    ws = await connect(client, token)
    for _ in range(3):
        await ws.send_json(PLAY)
    await asyncio.sleep(0.05)
    assert controller.calls == 1  # the first is running, two are waiting
    removal = asyncio.create_task(remove_phone(client.app, phone.number))
    await asyncio.sleep(0)
    controller.gate.set()
    await removal
    await asyncio.sleep(0.05)
    assert controller.calls == 1


async def test_every_command_rechecks_the_pairing(client, controller, pairing):
    phone, token = pair_directly(pairing)
    ws = await connect(client, token)
    pairing.remove(phone.number)  # only unpaired: nothing has closed the connection
    await ws.send_json(PLAY)
    assert (await ws.receive(timeout=2)).type is WSMsgType.CLOSE
    assert controller.calls == 0


# --- damaged devices.json

async def test_damaged_file_refuses_every_phone_but_lets_them_keep_the_token(
        aiohttp_client, controller, pairing):
    _, token = pair_directly(pairing)
    pairing.path.write_text("broken")
    client = await aiohttp_client(create_app(controller, Pairing(pairing.path), HOST))
    ws = await client.ws_connect("/ws", origin=ORIGIN)
    await ws.send_json({"type": "auth", "token": token})
    await assert_closed_silently(ws, server.CLOSE_UNAVAILABLE)
    assert (await request_pairing(client, "x")).status == 403
    assert controller.calls == 0
    assert pairing.path.read_text() == "broken"


# --- only the laptop's own tray can pair or remove phones

def test_these_are_all_the_addresses_other_devices_can_open(controller, pairing):
    app = create_app(controller, pairing, HOST)
    routes = {(route.method, route.resource.canonical) for route in app.router.routes()}
    assert routes == {("GET", "/"), ("HEAD", "/"), ("POST", "/api/pair"), ("GET", "/ws"), ("HEAD", "/ws"),
                      ("GET", "/assets"), ("HEAD", "/assets")}


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE"])
@pytest.mark.parametrize("path", [
    "/pair", "/api/code", "/api/new_code", "/api/qr", "/api/remove", "/api/phones", "/api/phones/1",
    "/api/reset", "/remove", "/tray", "/logs", "/laze.log", "/devices.json", "/assets/../devices.json",
])
async def test_another_device_cannot_open_pairing_or_remove_phones(client, pairing, monkeypatch, method, path):
    phone, _ = pair_directly(pairing)
    monkeypatch.setattr(web.BaseRequest, "remote", PHONE_ADDRESS)
    response = await client.request(method, path, headers={"Origin": ORIGIN})
    assert response.status in (403, 404, 405)
    assert pairing._code is None and pairing.phones == [phone]


@pytest.mark.parametrize("action", [
    "pair", "new_code", "remove", "remove_phone", "reset", "set_damaged_file_aside", "quit", "phones"])
async def test_even_a_paired_phone_cannot_pair_or_remove(client, controller, pairing, action):
    phone, token = pair_directly(pairing)
    ws = await connect(client, token)
    for extra in ({}, {"value": phone.number}):
        await ws.send_json({"type": "cmd", "id": "c-1", "action": action, "sent": time.time()} | extra)
        assert (await ws.receive_json(timeout=2))["code"] == "invalid"
    assert pairing._code is None and pairing.phones == [phone]
