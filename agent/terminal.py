import asyncio
import io
import os
import threading

import segno
from aiohttp import web

from agent import __version__
from agent.pairing import CODE_LIFETIME_S
from agent.server import CONNECTED, PAIRING, PORT, remove_phone

HELP = "Type a command, then Enter:  n = new QR   l = list phones   r 1 = remove phone 1   Ctrl+C = quit"


def show_qr(app: web.Application, host: str) -> None:
    # After '#', so browsers never send the code as part of an address.
    link = f"http://{host}:{PORT}/#code={app[PAIRING].new_code()}"
    qr = io.StringIO()
    segno.make(link, error="l").terminal(out=qr, compact=True)
    print(f"\n{qr.getvalue()}\nScan the QR, or open this link:\n{link}\n"
          f"It works once, within {CODE_LIFETIME_S // 60} minutes.\n", flush=True)


def show_phones(app: web.Application) -> None:
    connected = app[CONNECTED].values()
    for p in app[PAIRING].phones:
        print(f"  Phone {p.number}: paired {p.paired_at.replace('T', ' ')}, "
              f"{'connected' if p in connected else 'not connected'}", flush=True)
    if not app[PAIRING].phones:
        print("No phones are paired. Type n for a QR.", flush=True)


def show_damaged(app: web.Application) -> None:
    print("\nPROBLEM: the list of paired phones is damaged or can't be read:\n"
          f"  {app[PAIRING].path}\n"
          "Every phone is refused, and the file has not been changed.\n"
          "Either repair the file and restart Laze, or type  reset  to keep it under\n"
          "another name and start again with no phones paired.\n", flush=True)


async def run_command(app: web.Application, host: str, line: str) -> None:
    pairing = app[PAIRING]
    match line.lower().split():
        case []:
            pass
        case ["reset"] if pairing.damaged:
            print(f"The damaged file is now {pairing.set_damaged_file_aside()}")
            show_qr(app, host)
        case _ if pairing.damaged:
            show_damaged(app)
        case ["n"]:
            show_qr(app, host)
        case ["l"]:
            show_phones(app)
        case ["r", number] if number.isdecimal():
            if await remove_phone(app, int(number)):
                print(f"Phone {number} was removed and disconnected.", flush=True)
            else:
                print(f"There is no phone {number}.", flush=True)
        case _:
            print(HELP, flush=True)


def start(app: web.Application, host: str) -> None:
    """Show the opening screen, then obey typed commands. Call from the event loop."""
    loop = asyncio.get_running_loop()

    async def run(line: str) -> None:
        try:
            await run_command(app, host, line)
        except OSError as exc:
            print(f"That didn't work: {exc}", flush=True)

    def read() -> None:
        # os.read, not input(): a thread waiting in input() can crash Python on exit.
        while data := os.read(0, 1024):
            for line in data.decode(errors="replace").splitlines():
                asyncio.run_coroutine_threadsafe(run(line), loop)

    print(f"Laze {__version__} is running at http://{host}:{PORT}", flush=True)
    if app[PAIRING].damaged:
        show_damaged(app)
    elif app[PAIRING].phones:
        print("Already paired, so no QR is needed. Type n to pair another phone.", flush=True)
        show_phones(app)
    else:
        show_qr(app, host)
    print(HELP, flush=True)
    threading.Thread(target=read, daemon=True).start()
