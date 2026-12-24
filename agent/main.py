import argparse
import errno
import logging
import os
import socket
import sys
from ipaddress import ip_address
from pathlib import Path

from aiohttp import web

from agent import terminal
from agent.controllers.windows import WindowsController
from agent.pairing import Pairing
from agent.server import LOOPBACK, PORT, create_app


def lan_ip() -> str:
    """The laptop's own address on the network it uses by default."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", PORT))  # UDP: picks a route, sends nothing
            ip = s.getsockname()[0]
    except OSError:
        sys.exit("The laptop isn't connected to a network. Connect to Wi-Fi, then start Laze again.")
    if not ip_address(ip).is_private:
        sys.exit(f"{ip} is a public internet address, so Laze won't open there.")
    return ip


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    sys.stdout.reconfigure(encoding="utf-8")  # the QR's block characters
    parser = argparse.ArgumentParser(prog="laze")
    parser.add_argument("--local", action="store_true", help="only this laptop can connect")
    host = LOOPBACK if parser.parse_args().local else lan_ip()
    pairing = Pairing(Path(os.environ["APPDATA"]) / "Laze" / "devices.json")
    running: list[web.Application] = []

    async def app() -> web.Application:
        running.append(create_app(await WindowsController.create(), pairing, host))
        return running[0]

    try:
        # run_app calls print once it is listening, so a QR never appears too early.
        web.run_app(app(), port=PORT, host=sorted({LOOPBACK, host}), shutdown_timeout=2,
                    print=lambda *_: terminal.start(running[0], host))
    except OSError as exc:
        if exc.errno in (errno.EADDRINUSE, errno.WSAEADDRINUSE):
            sys.exit(f"Port {PORT} is already in use. Is Laze already running in another window?")
        raise


if __name__ == "__main__":
    main()
