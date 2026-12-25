import asyncio
import logging
import time
from contextlib import suppress
from ipaddress import ip_address
from pathlib import Path

from aiohttp import WSCloseCode, WSMsgType, web
from aiohttp.http import HttpProcessingError

from agent.controllers import ActionFailed
from agent.pairing import Pairing, Phone
from agent.protocol import InvalidMessage, parse_auth, parse_message, parse_pair

PORT = 8765
LOOPBACK = "127.0.0.1"
AUTH_TIMEOUT_S = 5
REQUEST_LIMIT_S = 5
TOO_LATE_S = 2
CLOSE_NOT_PAIRED = 4401  # the phone forgets its token
CLOSE_NO_TOKEN = 4408
CLOSE_UNAVAILABLE = 4503  # devices.json is damaged: the phone keeps its token
DIST = Path(__file__).parent.parent / "web" / "dist"
CONTROLLER = web.AppKey("controller", object)
PAIRING = web.AppKey("pairing", Pairing)
ORIGINS = web.AppKey("origins", frozenset)
CONNECTED = web.AppKey("connected", dict[web.WebSocketResponse, Phone])
CHANGED = web.AppKey("changed", set[asyncio.Event])  # one per connection

log = logging.getLogger(__name__)


def worth_logging(record: logging.LogRecord) -> bool:
    """Not a request that was cut off or garbled: a stranger could send enough to push out the real history."""
    return not (record.exc_info and isinstance(
        record.exc_info[1], (ConnectionResetError, web.RequestPayloadError, HttpProcessingError)))


logging.getLogger("aiohttp.server").addFilter(worth_logging)


@web.middleware
async def private_addresses_only(request: web.Request, handler):
    if not request.remote or not ip_address(request.remote).is_private:
        raise web.HTTPForbidden(text="address not allowed")
    return await handler(request)


def check_origin(request: web.Request) -> None:
    if request.headers.get("Origin") not in request.app[ORIGINS]:
        raise web.HTTPForbidden(text="origin not allowed")


async def index(request: web.Request) -> web.FileResponse:
    # No framing: another site could otherwise trick a click onto our button.
    # No caching: a phone would keep asking for script files that a rebuild removed.
    return web.FileResponse(DIST / "index.html", headers={
        "X-Frame-Options": "DENY", "Cache-Control": "no-cache"})


async def pair(request: web.Request) -> web.Response:
    check_origin(request)
    try:
        async with asyncio.timeout(REQUEST_LIMIT_S):
            code = parse_pair(await request.read())
    except InvalidMessage as exc:
        raise web.HTTPBadRequest(text=str(exc)) from None
    except TimeoutError:
        raise web.HTTPRequestTimeout from None
    result = request.app[PAIRING].redeem(code)
    if result is None:
        raise web.HTTPForbidden(text="code not valid")
    phone, token = result
    log.info("phone %d paired", phone.number)
    return web.json_response({"token": token}, headers={"Cache-Control": "no-store"})


async def authenticate(ws: web.WebSocketResponse, pairing: Pairing) -> Phone | None:
    """Return the paired phone, or close the connection without a message."""
    try:
        # One limit for the whole wait: receive()'s own restarts on every ping.
        async with asyncio.timeout(AUTH_TIMEOUT_S):
            msg = await ws.receive()
    except TimeoutError:
        await ws.close(code=CLOSE_NO_TOKEN)
        return None
    if pairing.damaged:
        await ws.close(code=CLOSE_UNAVAILABLE)
        return None
    phone = None
    if msg.type is WSMsgType.TEXT:
        try:
            phone = pairing.verify(parse_auth(msg.data))
        except InvalidMessage:
            pass
    if phone is None:
        await ws.close(code=CLOSE_NOT_PAIRED)
    return phone


async def websocket(request: web.Request) -> web.WebSocketResponse:
    check_origin(request)
    pairing, connected = request.app[PAIRING], request.app[CONNECTED]
    ws = web.WebSocketResponse(max_msg_size=4096, heartbeat=20, timeout=1)
    await ws.prepare(request)
    phone = await authenticate(ws, pairing)
    if phone is None:
        return ws
    controller = request.app[CONTROLLER]
    connected[ws] = phone
    changed = asyncio.Event()
    request.app[CHANGED].add(changed)
    tasks: set[asyncio.Task] = set()

    def start(coroutine) -> None:
        task = asyncio.create_task(coroutine)
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    try:
        await ws.send_json({"type": "hello", "time": time.time()})
        start(send_changes(ws, controller, changed, lambda: phone in pairing.phones))
        async for msg in ws:
            # Checked every time: a removed phone's waiting commands must not run.
            if phone not in pairing.phones or msg.type is WSMsgType.ERROR:
                break
            reply, confirmation = await reply_to(msg, controller)
            if confirmation:
                start(report_failure(ws, reply["id"], confirmation))
            await ws.send_json(reply)
    except ConnectionResetError:
        pass  # the phone left, or was removed, before our reply
    finally:
        for task in list(tasks):
            task.cancel()
        request.app[CHANGED].discard(changed)
        del connected[ws]
    return ws


async def send_changes(ws, controller, changed: asyncio.Event, is_paired) -> None:
    """Send the state now and after each change. A slow phone skips to the newest."""
    sent = None
    try:
        while is_paired():
            changed.clear()
            state = {"type": "state"} | controller.state()
            if state != sent:
                await ws.send_json(state)
                sent = state
            await changed.wait()
    except ConnectionResetError:
        pass
    except Exception:
        log.exception("reading the state failed")
        await ws.close(code=WSCloseCode.INTERNAL_ERROR)  # the phone reconnects and retries


async def report_failure(ws, cmd_id: str, confirmation) -> None:
    """Tell the phone if an accepted request turns out to have done nothing."""
    try:
        await confirmation
    except Exception as exc:
        with suppress(ConnectionResetError):
            await ws.send_json(failure(cmd_id, exc))


def failure(cmd_id: str, exc: Exception) -> dict:
    if not isinstance(exc, ActionFailed):
        log.error("action failed", exc_info=exc)
        exc = "Windows could not do that"
    return {"type": "error", "id": cmd_id, "code": "failed", "message": str(exc)}


async def reply_to(msg, controller) -> tuple[dict, object]:
    """Answer a ping or run a command. Return the reply, and a confirmation to wait for or None."""
    try:
        if msg.type is not WSMsgType.TEXT:
            raise InvalidMessage("expected text")
        command = parse_message(msg.data)
    except InvalidMessage as exc:
        return {"type": "error", "code": "invalid", "message": str(exc)}, None
    if command is None:
        return {"type": "pong", "time": time.time()}, None
    cmd_id, action, args, sent = command
    try:
        # After Wi-Fi drops, the network can still deliver old taps once it is back.
        if not time.time() - sent < TOO_LATE_S:
            raise ActionFailed("That tap arrived too late, so Laze ignored it")
        # Safe: parse_message only returns names from the fixed list in protocol.py.
        confirmation = await getattr(controller, action)(*args)
    except Exception as exc:
        return failure(cmd_id, exc), None
    return {"type": "ack", "id": cmd_id}, confirmation


async def remove_phone(app: web.Application, number: int) -> bool:
    """Unpair a phone, then close its connections."""
    phone = app[PAIRING].remove(number)
    if phone is None:
        return False
    log.info("phone %d removed", number)
    await asyncio.gather(*(ws.close(code=CLOSE_NOT_PAIRED)
                           for ws, owner in list(app[CONNECTED].items()) if owner == phone))
    return True


async def close_all(app: web.Application) -> None:
    await asyncio.gather(*(ws.close(code=WSCloseCode.GOING_AWAY) for ws in list(app[CONNECTED])))


def create_app(controller, pairing: Pairing, host: str = LOOPBACK) -> web.Application:
    app = web.Application(middlewares=[private_addresses_only], client_max_size=1024)
    app[CONTROLLER] = controller
    app[PAIRING] = pairing
    app[CONNECTED] = {}
    app[CHANGED] = set()
    controller.on_change = lambda: [event.set() for event in app[CHANGED]]
    # Fixed at startup: never derived from a request, which an attacker controls.
    app[ORIGINS] = frozenset(f"http://{h}:{PORT}" for h in (LOOPBACK, "localhost", host))
    app.on_shutdown.append(close_all)
    app.router.add_get("/", index)
    app.router.add_post("/api/pair", pair)
    app.router.add_get("/ws", websocket)
    app.router.add_static("/assets", DIST / "assets")
    return app
