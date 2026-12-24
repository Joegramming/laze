import argparse
import errno
import logging
import os
import socket
import sys
from ipaddress import ip_address
from logging.handlers import RotatingFileHandler
from pathlib import Path

from aiohttp import web

from agent import __version__, terminal
from agent.controllers.windows import WindowsController
from agent.pairing import Pairing, copy_old_list
from agent.server import LOOPBACK, PORT, create_app


log = logging.getLogger("agent.main")  # __name__ is "__main__" when started with -m


def start_log(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), RotatingFileHandler(
            folder / "laze.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")])
    logging.getLogger("agent").setLevel(logging.INFO)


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
    sys.stdout.reconfigure(encoding="utf-8")  # the QR's block characters
    parser = argparse.ArgumentParser(prog="laze")
    parser.add_argument("--local", action="store_true", help="only this laptop can connect")
    host = LOOPBACK if parser.parse_args().local else lan_ip()
    folder = Path(os.environ["LOCALAPPDATA"]) / "Laze"
    start_log(folder)
    log.info("Laze %s starting", __version__)
    devices = folder / "devices.json"
    try:
        copy_old_list(Path(os.environ["APPDATA"]) / "Laze" / "devices.json", devices)
    except OSError as exc:
        sys.exit(f"Laze couldn't copy your paired phones to {folder}, so it stopped.\n"
                 f"Nothing was lost. Start Laze again to retry.\n{exc}")
    pairing = Pairing(devices)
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
