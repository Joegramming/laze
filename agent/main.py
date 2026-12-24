import logging

from aiohttp import web

from agent.controllers.windows import WindowsController
from agent.server import PORT, create_app


async def app() -> web.Application:
    return create_app(await WindowsController.create())


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    # Loopback only: other devices cannot connect until pairing exists.
    web.run_app(app(), host="127.0.0.1", port=PORT)
