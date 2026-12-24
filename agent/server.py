import logging
from pathlib import Path

from aiohttp import WSMsgType, web

from agent.protocol import InvalidMessage, parse_command

PORT = 8765
LOOPBACK = "127.0.0.1"
DIST = Path(__file__).parent.parent / "web" / "dist"
CONTROLLER = web.AppKey("controller", object)
ORIGINS = web.AppKey("origins", frozenset)
DEVICES = web.AppKey("devices", frozenset)

log = logging.getLogger(__name__)


@web.middleware
async def known_devices_only(request: web.Request, handler):
    if request.remote not in request.app[DEVICES]:
        raise web.HTTPForbidden(text="device not allowed")
    return await handler(request)


async def index(request: web.Request) -> web.FileResponse:
    # No framing: another site could otherwise trick a click onto our button.
    # No caching: a phone would keep asking for script files that a rebuild removed.
    return web.FileResponse(DIST / "index.html", headers={
        "X-Frame-Options": "DENY", "Cache-Control": "no-cache"})


async def websocket(request: web.Request) -> web.WebSocketResponse:
    if request.headers.get("Origin") not in request.app[ORIGINS]:
        raise web.HTTPForbidden(text="origin not allowed")

    ws = web.WebSocketResponse(max_msg_size=4096)
    await ws.prepare(request)
    async for msg in ws:
        if msg.type is WSMsgType.ERROR:
            break
        try:
            if msg.type is not WSMsgType.TEXT:
                raise InvalidMessage("expected text")
            cmd_id, action = parse_command(msg.data)
        except InvalidMessage as exc:
            await ws.send_json({"type": "error", "code": "invalid", "message": str(exc)})
            continue
        try:
            if action == "play_pause":
                await request.app[CONTROLLER].play_pause()
        except Exception:
            log.exception("%s failed", action)
            await ws.send_json({"type": "error", "id": cmd_id, "code": "failed",
                                "message": "Windows could not do that"})
        else:
            await ws.send_json({"type": "ack", "id": cmd_id})
    return ws


def create_app(controller, lan_ip: str | None = None, phone: str | None = None) -> web.Application:
    app = web.Application(middlewares=[known_devices_only])
    app[CONTROLLER] = controller
    # Fixed at startup: never derived from a request, which an attacker controls.
    app[ORIGINS] = frozenset(
        f"http://{host}:{PORT}" for host in (LOOPBACK, "localhost", lan_ip) if host)
    app[DEVICES] = frozenset(ip for ip in (LOOPBACK, phone) if ip)
    app.router.add_get("/", index)
    app.router.add_get("/ws", websocket)
    app.router.add_static("/assets", DIST / "assets")
    return app
