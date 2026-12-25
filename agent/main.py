import argparse
import asyncio
import ctypes
import errno
import logging
import os
import socket
import sys
from contextlib import suppress
from ipaddress import ip_address
from logging.handlers import RotatingFileHandler
from pathlib import Path

from aiohttp import web

from agent import __version__
from agent.controllers.windows import WindowsController
from agent.network import home_ip
from agent.pairing import Pairing, copy_old_list
from agent.server import LOOPBACK, PORT, REQUEST_LIMIT_S, create_app
from agent.tray import Tray

MUTEX = "Local\\Laze"
ERROR_ALREADY_EXISTS = 183
MAX_PER_ADDRESS = 20  # a phone's browser needs about 7

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
log = logging.getLogger("agent.main")  # __name__ is "__main__" when started with -m


def start_log(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), RotatingFileHandler(
            folder / "laze.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")])
    logging.getLogger("agent").setLevel(logging.INFO)


def show_error(text: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, text, "Laze", 0x10010)  # error icon, brought to the front


def lan_ip() -> str:
    """The laptop's own address on its Wi-Fi or Ethernet, or else on the network it uses by default."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", PORT))  # UDP: picks a route, sends nothing
            ip = s.getsockname()[0]
    except OSError:
        sys.exit("The laptop isn't connected to a network. Connect to Wi-Fi, then start Laze again.")
    ip = home_ip() or ip  # with a VPN on, the default network is the VPN, which the phone can't reach
    if not ip_address(ip).is_private:
        sys.exit(f"{ip} is a public internet address, so Laze won't open there.")
    return ip


def claim_only_copy() -> int | None:
    """Hold a lock that Windows drops when Laze ends, even in a crash. None: another copy has it."""
    mutex = kernel32.CreateMutexW(None, False, MUTEX)
    if mutex and ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(mutex)
        return None
    return mutex


class Connection(socket.socket):
    """If the other side is already gone, shutdown fails, and asyncio would then never close the connection."""

    def shutdown(self, how: int) -> None:
        with suppress(ConnectionError):
            super().shutdown(how)


class KeepListening(asyncio.IocpProactor):
    """Keep accepting connections, but only so many at a time from each address.

    Without this, one connection cut off too early makes asyncio stop accepting any, for good.
    The limit is per address, so a stranger can't use up the places and keep your phone out.
    """

    def __init__(self) -> None:
        super().__init__()
        self._from: dict[str, list[socket.socket]] = {}

    def _get_accept_socket(self, family: int) -> socket.socket:  # asyncio's own, but with our class
        connection = Connection(family)
        connection.settimeout(0)
        return connection

    def accept(self, listener: socket.socket) -> asyncio.Task:
        return asyncio.get_running_loop().create_task(self._accept(listener))

    async def _accept(self, listener: socket.socket):
        while True:
            waiting = super().accept(listener)  # outside the try: this fails if the listener itself is broken
            try:
                connection, address = await waiting
            except OSError:
                continue  # only that connection is lost
            if self._has_room(connection, address[0]):
                return connection, address
            connection.close()

    def _has_room(self, connection: socket.socket, ip: str) -> bool:
        still_open = {}
        for other, sockets in self._from.items():
            if left := [s for s in sockets if s.fileno() != -1]:  # -1: closed
                still_open[other] = left
        self._from = still_open
        mine = still_open.setdefault(ip, [])
        if len(mine) >= MAX_PER_ADDRESS:
            return False
        mine.append(connection)
        return True


def main() -> None:
    """Run Laze. There is no terminal, so every failure must end in a message box."""
    mutex = claim_only_copy()
    if not mutex:
        show_error("Laze is already running. Look for the moon icon near the clock, or behind the ^ arrow.")
        sys.exit(1)
    try:
        run()
        return
    except SystemExit as exc:
        problem = exc.code
        log.error("stopped: %s", problem)
    except Exception as exc:
        problem = f"Laze crashed: {exc or type(exc).__name__}\n\nThe details are in laze.log in %LOCALAPPDATA%\\Laze."
        log.exception("Laze crashed")
    finally:
        kernel32.CloseHandle(mutex)  # so Laze can start again while the message is open
    show_error(str(problem))
    sys.exit(1)


def run() -> None:
    """Returns after Quit. Exits with a message if Laze can't start or go on."""
    folder = Path(os.environ["LOCALAPPDATA"]) / "Laze"
    start_log(folder)
    log.info("Laze %s starting", __version__)
    parser = argparse.ArgumentParser(prog="laze", add_help=False)
    parser.error = sys.exit
    parser.add_argument("--local", action="store_true", help="only this laptop can connect")
    host = LOOPBACK if parser.parse_args().local else lan_ip()
    devices = folder / "devices.json"
    try:
        copy_old_list(Path(os.environ["APPDATA"]) / "Laze" / "devices.json", devices)
    except OSError as exc:
        sys.exit(f"Laze couldn't copy your paired phones to {folder}, so it stopped.\n"
                 f"Nothing was lost. Start Laze again to retry.\n{exc}")
    pairing = Pairing(devices)
    running: list[web.Application] = []
    tray: list[Tray] = []

    async def app() -> web.Application:
        running.append(create_app(await WindowsController.create(), pairing, host))
        return running[0]

    try:
        # run_app calls print once it is listening, so a QR never appears too early.
        # It returns once it has stopped listening and closed every connection.
        web.run_app(app(), port=PORT, host=sorted({LOOPBACK, host}), shutdown_timeout=2,
                    keepalive_timeout=REQUEST_LIMIT_S,  # also for a connection that never asks for anything
                    loop=asyncio.ProactorEventLoop(KeepListening()),
                    print=lambda *_: tray.append(Tray(running[0], host, folder / "laze.log")))
    except OSError as exc:
        if exc.errno in (errno.EADDRINUSE, errno.WSAEADDRINUSE):
            sys.exit(f"Port {PORT} is already in use by another program or an older Laze. Close it, then start Laze again.")
        raise
    finally:
        for t in tray:
            t.close()
    log.info("Laze stopped")
    if tray and tray[0].error:
        sys.exit(f"Laze had to stop, and your phone can't use it until you start it again.\n\n{tray[0].error}")


if __name__ == "__main__":
    code = 1
    try:
        main()
        code = 0
    finally:
        # Skip Python's own clean-up: winrt can crash in it while a player is changing,
        # and a crashed Laze.exe stays open long enough to block the uninstaller.
        logging.shutdown()
        os._exit(code)
