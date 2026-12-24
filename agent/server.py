import asyncio
import logging
from ipaddress import ip_address
from pathlib import Path

from aiohttp import WSCloseCode, WSMsgType, web

from agent.pairing import Pairing, Phone
from agent.protocol import InvalidMessage, parse_auth, parse_command, parse_pair

PORT = 8765
LOOPBACK = "127.0.0.1"
AUTH_TIMEOUT_S = 5
CLOSE_NOT_PAIRED = 4401  # the phone forgets its token
CLOSE_NO_TOKEN = 4408
CLOSE_UNAVAILABLE = 4503  # devices.json is damaged: the phone keeps its token
DIST = Path(__file__).parent.parent / "web" / "dist"
CONTROLLER = web.AppKey("controller", object)
PAIRING = web.AppKey("pairing", Pairing)
ORIGINS = web.AppKey("origins", frozenset)
CONNECTED = web.AppKey("connected", dict[web.WebSocketResponse, Phone])

log = logging.getLogger(__name__)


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
        code = parse_pair(await request.read())
    except InvalidMessage as exc:
        raise web.HTTPBadRequest(text=str(exc)) from None
    result = request.app[PAIRING].redeem(code)
    if result is None:
        raise web.HTTPForbidden(text="code not valid")
    phone, token = result
    print(f"Phone {phone.number} is now paired.", flush=True)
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
    connected[ws] = phone
    try:
        await ws.send_json({"type": "hello"})
        async for msg in ws:
            # Checked every time: a removed phone's waiting commands must not run.
            if phone not in pairing.phones or msg.type is WSMsgType.ERROR:
                break
            await ws.send_json(await reply_to(msg, request.app[CONTROLLER]))
    except ConnectionResetError:
        pass  # the phone left, or was removed, before our reply
    finally:
        del connected[ws]
    return ws


async def reply_to(msg, controller) -> dict:
    try:
        if msg.type is not WSMsgType.TEXT:
            raise InvalidMessage("expected text")
        cmd_id, action = parse_command(msg.data)
    except InvalidMessage as exc:
        return {"type": "error", "code": "invalid", "message": str(exc)}
    try:
        if action == "play_pause":
            await controller.play_pause()
    except Exception:
        log.exception("%s failed", action)
        return {"type": "error", "id": cmd_id, "code": "failed",
                "message": "Windows could not do that"}
    return {"type": "ack", "id": cmd_id}


async def remove_phone(app: web.Application, number: int) -> bool:
    """Unpair a phone, then close its connections."""
    phone = app[PAIRING].remove(number)
    if phone is None:
        return False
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
    # Fixed at startup: never derived from a request, which an attacker controls.
    app[ORIGINS] = frozenset(f"http://{h}:{PORT}" for h in (LOOPBACK, "localhost", host))
    app.on_shutdown.append(close_all)
    app.router.add_get("/", index)
    app.router.add_post("/api/pair", pair)
    app.router.add_get("/ws", websocket)
    app.router.add_static("/assets", DIST / "assets")
    return app
