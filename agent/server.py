import logging
from pathlib import Path

from aiohttp import WSMsgType, web

from agent.protocol import InvalidMessage, parse_command

PORT = 8765
# Fixed list: never derived from the request, which an attacker controls.
ALLOWED_ORIGINS = frozenset({f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"})
INDEX = Path(__file__).parent.parent / "web" / "index.html"
CONTROLLER = web.AppKey("controller", object)

log = logging.getLogger(__name__)


async def index(request: web.Request) -> web.FileResponse:
    # No framing: another site could otherwise trick a click onto our button.
    return web.FileResponse(INDEX, headers={"X-Frame-Options": "DENY"})


async def websocket(request: web.Request) -> web.WebSocketResponse:
    if request.headers.get("Origin") not in ALLOWED_ORIGINS:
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


def create_app(controller) -> web.Application:
    app = web.Application()
    app[CONTROLLER] = controller
    app.router.add_get("/", index)
    app.router.add_get("/ws", websocket)
    return app
