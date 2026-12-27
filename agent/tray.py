"""The tray icon and its windows.

Three threads: the server's, the icon's and the windows'. Only the server's thread may
touch phones and connections, so the windows hand it work through _ask and wait.
A fourth only looks for updates.
"""
import asyncio
import ctypes
import gc
import io
import logging
import os
import queue
import threading
import time
import tkinter as tk
from collections.abc import Callable, Coroutine
from contextlib import suppress
from pathlib import Path
from tkinter import messagebox, ttk

import pystray
import segno
from aiohttp import web
from PIL import Image, ImageDraw
from pystray._util import win32

from agent import __version__
from agent.network import address_changed, current_ip
from agent.pairing import CODE_LIFETIME_S, Phone
from agent.server import CONNECTED, LOOPBACK, PAIRING, PORT, remove_phone
from agent.update import RELEASE_PAGE, newer_version

START_LIMIT_S = 10
ANSWER_LIMIT_S = 5
UPDATE_DELAY_S = 5
UPDATE_EVERY_S = 24 * 60 * 60

log = logging.getLogger(__name__)


def moon() -> Image.Image:
    image = Image.new("RGBA", (64, 64))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, 60, 60), fill="#e8e4d8", outline="#77736a", width=2)
    for crater in ((18, 16, 30, 28), (36, 30, 50, 44), (20, 40, 28, 48)):
        draw.ellipse(crater, fill="#bdb8aa")
    return image


def is_shown(icon: pystray.Icon) -> bool:
    """Ask Windows. pystray says an icon is visible even when Windows refused it."""
    return bool(win32.Shell_NotifyIcon(win32.NIM_MODIFY, win32.NOTIFYICONDATAW(
        cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW), hWnd=icon._hwnd, hID=id(icon), uFlags=0)))


class Tray:
    """Create on the server's event loop once it is listening."""

    def __init__(self, app: web.Application, host: str, log_file: Path) -> None:
        self.error: str | None = None  # why Laze had to stop
        self._app, self._host, self._log_file = app, host, log_file
        self._loop = asyncio.get_running_loop()
        self._stopping = False
        self._closed = threading.Event()
        self._icon: pystray.Icon | None = None
        self._icon_shown = threading.Event()
        self._window: tk.Toplevel | None = None  # one at a time
        self._update: str | None = None  # a newer version of Laze
        self._todo: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()  # for the windows' thread
        self._todo.put(self._open_first_window)
        self._loop.call_later(START_LIMIT_S, self._check_started)
        # Daemon: a thread stuck in an open dialog can't keep Laze alive.
        self._threads = [threading.Thread(target=self._guard, args=(run,), daemon=True)
                         for run in (self._run_icon, self._run_windows)]
        for thread in self._threads:
            thread.start()

    # --- stopping

    def quit(self) -> None:
        """Stop the server, from any thread. main() then closes the icon and windows."""
        with suppress(RuntimeError):  # the loop has already closed
            self._loop.call_soon_threadsafe(self._stop_server)

    def _stop_server(self) -> None:
        if not self._stopping:  # a second GracefulExit would cut the clean-up short
            self._stopping = True
            raise web.GracefulExit

    def close(self) -> None:
        """Take the icon away and end both threads. Call once the server has stopped."""
        self._stopping = True
        self._closed.set()
        if self._icon:
            self._icon.stop()
        self._todo.put(lambda: self._root.quit())
        for thread in self._threads:
            thread.join(2)

    def _fail(self, reason: object) -> None:
        if not self._stopping:
            self.error = self.error or str(reason)
        self.quit()

    def _guard(self, run: Callable[[], None]) -> None:
        """If the icon or the windows end, stop Laze: there would be no way to quit it."""
        try:
            run()
            self._fail("The tray icon closed unexpectedly.")
        except Exception as exc:
            log.exception("the tray failed")
            self._fail(exc)

    def _check_started(self) -> None:
        if not self._icon_shown.is_set():
            self._fail("The tray icon didn't appear in time.")

    # --- the icon's thread

    def _run_icon(self) -> None:
        item = pystray.MenuItem
        self._icon = pystray.Icon("laze", moon(), f"Laze {__version__}", pystray.Menu(
            item("Pair a phone", lambda: self._todo.put(self._pair)),
            item("Remove a phone", lambda: self._todo.put(self._remove)),
            item("Open logs", lambda: self._todo.put(lambda: os.startfile(self._log_file))),
            item(lambda _: f"Get Laze {self._update}", lambda: self._todo.put(lambda: os.startfile(RELEASE_PAGE)),
                 visible=lambda _: self._update is not None),
            pystray.Menu.SEPARATOR,
            item("Quit", self.quit)))
        self._icon.run(setup=self._show_icon)

    def _show_icon(self, icon: pystray.Icon) -> None:
        try:
            icon.visible = True
            if not is_shown(icon):
                raise RuntimeError("Windows refused the tray icon.")
            self._icon_shown.set()
        except Exception as exc:
            log.exception("the tray icon failed")
            self._fail(exc)
            return
        # Daemon, and not in _threads: a slow network must never hold up Quit, or stop Laze.
        threading.Thread(target=self._look_for_update, args=(icon,), daemon=True).start()

    # --- the update thread

    def _look_for_update(self, icon: pystray.Icon) -> None:
        wait, update = UPDATE_DELAY_S, None
        while not update:
            if self._closed.wait(wait):
                return
            wait, update = UPDATE_EVERY_S, newer_version()
        if self._closed.is_set():
            return
        self._update = update
        try:
            icon.update_menu()
            icon.notify("Right-click the moon to open the download page.", f"Laze {update} is available")
        except Exception:
            log.exception("couldn't show the update notice")

    # --- the windows' thread

    def _ask(self, work: Coroutine):
        """Run work on the server's thread and wait for the answer."""
        try:
            return asyncio.run_coroutine_threadsafe(work, self._loop).result(ANSWER_LIMIT_S)
        except RuntimeError:  # the server has already stopped
            work.close()
            raise

    def _run_windows(self) -> None:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # else Windows blurs the windows
        self._root = tk.Tk()
        self._root.withdraw()
        png = io.BytesIO()
        moon().save(png, "PNG")
        self._root.moon = tk.PhotoImage(master=self._root, data=png.getvalue())
        self._root.iconphoto(True, self._root.moon)
        self._root.report_callback_exception = self._show_problem
        self._work()
        self._root.mainloop()
        self._root.destroy()
        self._root = self._window = None
        gc.collect()  # Tk crashes Python if another thread frees its objects

    def _work(self) -> None:
        self._root.after(50, self._do_next)

    def _do_next(self) -> None:
        try:
            self._todo.get_nowait()()
        except queue.Empty:
            pass
        finally:
            self._work()

    def _show_problem(self, kind, exc, trace) -> None:
        if self._stopping:
            return  # the server is already gone, as asked
        log.error("a tray window failed", exc_info=(kind, exc, trace))
        messagebox.showerror("Laze", f"That didn't work: {exc or kind.__name__}")

    def _open(self, title: str) -> ttk.Frame:
        if self._window:
            self._window.destroy()
        self._window = tk.Toplevel(self._root)
        self._window.withdraw()  # until it is filled and centred
        self._window.title(title)
        self._window.resizable(False, False)
        self._window.attributes("-topmost", True)  # Windows would open it behind the others
        frame = ttk.Frame(self._window, padding=20)
        frame.pack()
        self._window.after_idle(self._root.eval, f"tk::PlaceWindow {self._window} center")
        return frame

    def _open_first_window(self) -> None:
        damaged, phones, _ = self._ask(self._status())
        # Not if the list is damaged: the warning is then still there once it is repaired.
        changed = (not damaged and self._host != LOOPBACK
                   and address_changed(self._log_file.with_name("last-address.txt"), self._host))
        if damaged or not phones:
            self._pair()
        elif changed:
            frame = self._open("Laze")
            ttk.Label(frame, text="Your laptop's address changed. Scan again to reconnect your phone.").pack()
            ttk.Button(frame, text="Pair a phone", command=self._pair).pack(pady=(10, 0))

    def _pair(self) -> None:
        damaged, before, _ = self._ask(self._status())
        if damaged:
            return self._explain_damage()
        # Laze picks its address at startup, so a QR for one it has since lost can't work.
        if self._host != LOOPBACK and (ip := current_ip()) != self._host:
            ttk.Label(self._open("Pair a phone"), text=(
                "Your laptop's address changed. If you trust this Wi-Fi, quit Laze and start it again." if ip else
                "Your laptop isn't connected to a network. Connect to Wi-Fi, then try again.")).pack()
            return
        link = self._ask(self._new_link())
        expires = time.monotonic() + CODE_LIFETIME_S
        png = io.BytesIO()
        scale = round(7 * self._root.winfo_fpixels("1i") / 96)  # the same size on any screen
        segno.make(link, error="l").save(png, kind="png", scale=scale)

        frame = self._open("Pair a phone")
        image = tk.PhotoImage(master=frame, data=png.getvalue())
        code = ttk.Frame(frame)
        code.pack()
        ttk.Label(code, text="Scan this with your phone's camera, or open the link:").pack()
        qr = ttk.Label(code, image=image)
        qr.image = image  # Tk shows a blank picture if Python drops it

        def gone(_) -> None:
            # Drop it here: if the server's thread did, both threads could wait for each other.
            qr.image = None
            self._ask(self._cancel(link))

        qr.bind("<Destroy>", gone)
        qr.pack(pady=10)
        entry = ttk.Entry(code, width=len(link), justify="center")
        entry.insert(0, link)
        entry.configure(state="readonly")
        entry.pack()
        text = ttk.Label(frame, name="text")
        text.pack(pady=10)
        ttk.Button(frame, text="New QR", command=self._pair).pack()

        def tick() -> None:
            _, phones, _ = self._ask(self._status())
            left = round(expires - time.monotonic())
            new = [phone for phone in phones if phone not in before]
            if new:
                text.configure(text=f"Phone {new[0].number} is now paired. You can close this window.")
            elif left <= 0:
                text.configure(text="This QR has expired.")
            else:
                text.configure(text=f"It works once, for {left // 60}:{left % 60:02} more.")
                text.after(500, tick)
                return
            code.destroy()

        tick()

    def _remove(self) -> None:
        if self._ask(self._status())[0]:
            return self._explain_damage()
        frame = self._open("Remove a phone")
        shown = None

        def tick() -> None:
            nonlocal shown
            _, phones, connected = self._ask(self._status())
            if (phones, connected) != shown:
                shown = phones, connected
                for row in frame.winfo_children():
                    row.destroy()
                if not phones:
                    ttk.Label(frame, text="No phones are paired.").pack()
                for phone in phones:
                    row = ttk.Frame(frame)
                    row.pack(fill="x", pady=4)
                    ttk.Label(row, text=f"Phone {phone.number}, paired {phone.paired_at.replace('T', ' ')}, "
                              f"{'connected' if phone in connected else 'not connected'}").pack(side="left")
                    ttk.Button(row, text="Remove", command=lambda phone=phone: remove(phone)).pack(
                        side="right", padx=(20, 0))
            frame.after(1000, tick)

        def remove(phone: Phone) -> None:
            if messagebox.askyesno("Remove a phone", f"Remove Phone {phone.number}? "
                                   "It must scan a new QR to control this laptop again.",
                                   default="no", parent=frame):
                self._ask(remove_phone(self._app, phone.number))

        tick()

    def _explain_damage(self) -> None:
        if messagebox.askyesno(
                "Laze: every phone is refused",
                f"The list of paired phones is damaged or can't be read:\n{self._app[PAIRING].path}\n\n"
                "The file has not been changed. You can repair it and restart Laze.\n\n"
                "Or keep it under another name and start again with no phones paired?",
                icon="warning", default="no"):
            log.warning("damaged list set aside as %s", self._ask(self._set_aside()))
            self._pair()

    # --- run on the server's thread, through _ask

    async def _status(self) -> tuple[bool, list[Phone], set[Phone]]:
        pairing = self._app[PAIRING]
        return pairing.damaged, pairing.phones, set(self._app[CONNECTED].values())

    async def _new_link(self) -> str:
        # After '#', so browsers never send the code as part of an address.
        return f"http://{self._host}:{PORT}/#code={self._app[PAIRING].new_code()}"

    async def _cancel(self, link: str) -> None:
        self._app[PAIRING].cancel_code(link.partition("#code=")[2])

    async def _set_aside(self) -> Path:
        return self._app[PAIRING].set_damaged_file_aside()
