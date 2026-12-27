import asyncio
import socket
import struct
import threading
import time
from concurrent.futures import Future
from contextlib import suppress
from types import SimpleNamespace

import aiohttp
import pytest
from aiohttp import WSCloseCode

from agent import main, server, tray
from agent.pairing import Pairing
from agent.server import create_app
from agent.tray import Tray

HOST = "127.0.0.1"
ADDRESS, OLD_ADDRESS = "10.0.0.5", "10.0.0.4"
CHANGED = "Your laptop's address changed. Scan again to reconnect your phone."


class FakeIcon:
    """Stands in for the real icon, which would appear on the screen."""
    made = None

    def __init__(self, name, image, title, menu):
        FakeIcon.made = self
        self.title, self.menu, self.done, self.visible = title, menu, threading.Event(), False
        self.notices, self.menu_updates = [], 0

    def run(self, setup):
        threading.Thread(target=setup, args=(self,)).start()
        self.done.wait()

    def stop(self):
        self.done.set()

    def update_menu(self):
        self.menu_updates += 1

    def notify(self, message, title):
        self.notices.append(title)

    def click(self, text):
        next(item for item in self.menu if item.text == text)(self)


class Dialogs:
    """Answers the pop-up questions and records them."""
    def __init__(self):
        self.answer, self.asked, self.errors = True, [], []

    def askyesno(self, title, text, **_):
        self.asked.append(text)
        return self.answer

    def showerror(self, title, text):
        self.errors.append(text)


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("Laze")
    monkeypatch.setattr(server, "DIST", tmp_path)
    monkeypatch.setattr(tray.pystray, "Icon", FakeIcon)
    monkeypatch.setattr(tray, "is_shown", lambda icon: icon.visible)
    monkeypatch.setattr(tray, "newer_version", lambda: None)  # tests must not contact GitHub
    real_open = Tray._open

    def hidden(self, title):
        frame = real_open(self, title)
        self._window.attributes("-alpha", 0)  # invisible: tests must not flash on the screen
        self._window.after_idle(self._window.withdraw)  # right after it is placed
        return frame

    monkeypatch.setattr(Tray, "_open", hidden)


@pytest.fixture
def dialogs(monkeypatch):
    fake = Dialogs()
    monkeypatch.setattr(tray, "messagebox", fake)
    return fake


# --- the windows, with a real server

@pytest.fixture
def pairing(tmp_path):
    return Pairing(tmp_path / "devices.json")


@pytest.fixture
async def start(aiohttp_client, pairing, tmp_path, monkeypatch, dialogs):
    trays = []

    async def start(host=HOST):
        controller = SimpleNamespace(state=lambda: {"volume": 1})
        client = await aiohttp_client(create_app(controller, pairing, HOST))
        trays.append(Tray(client.app, host, tmp_path / "laze.log"))
        return client, trays[-1]

    monkeypatch.setattr(Tray, "quit", lambda self: None)
    monkeypatch.setattr(tray, "current_ip", lambda: ADDRESS)
    yield start
    for t in trays:
        await asyncio.to_thread(t.close)
        assert not any(thread.is_alive() for thread in t._threads)


async def in_window(t, look):
    """Run look on the windows' thread, as Tk requires."""
    answer = Future()

    def work():
        try:
            answer.set_result(look())
        except Exception as exc:
            answer.set_exception(exc)

    t._todo.put(work)
    return await asyncio.wait_for(asyncio.wrap_future(answer), 5)


def widgets(t):
    found, waiting = [], [t._window] if t._window else []
    while waiting:
        found.append(waiting.pop())
        waiting += found[-1].winfo_children()
    return found


async def texts(t):
    return await in_window(t, lambda: [
        w.get() if w.winfo_class() == "TEntry" else str(w.cget("text"))
        for w in widgets(t) if w.winfo_class() in ("TLabel", "TButton", "TEntry")])


async def wait_for_text(t, wanted):
    async with asyncio.timeout(5):
        while not (found := [text for text in await texts(t) if wanted in text]):
            await asyncio.sleep(0.05)
    return found[0]


async def press(t, text):
    await in_window(t, lambda: [w for w in widgets(t)
                                if w.winfo_class() == "TButton" and w.cget("text") == text][0].invoke())


async def connect(client, token):
    ws = await client.ws_connect("/ws", origin="http://127.0.0.1:8765")
    await ws.send_json({"type": "auth", "token": token})
    assert (await ws.receive_json(timeout=2))["type"] == "hello"
    assert (await ws.receive_json(timeout=2))["type"] == "state"
    return ws


async def redeem(client, link):
    return await client.post("/api/pair", json={"code": link.split("#code=")[1]},
                             headers={"Origin": "http://127.0.0.1:8765"})


async def test_first_start_shows_a_link_that_pairs_once(start):
    client, t = await start()
    link = await wait_for_text(t, "#code=")
    assert (await redeem(client, link)).status == 200
    await wait_for_text(t, "Phone 1 is now paired")
    assert not [text for text in await texts(t) if "#code=" in text]
    assert (await redeem(client, link)).status == 403


async def test_qr_expires_and_new_qr_replaces_it(start, monkeypatch):
    client, t = await start()
    old = await wait_for_text(t, "#code=")
    await press(t, "New QR")
    new = await wait_for_text(t, "#code=")
    assert new != old and (await redeem(client, old)).status == 403
    monkeypatch.setattr(tray, "CODE_LIFETIME_S", 0)
    await press(t, "New QR")
    await wait_for_text(t, "expired")
    assert not [text for text in await texts(t) if "#code=" in text]


async def test_closing_the_window_cancels_its_qr(start):
    client, t = await start()
    link = await wait_for_text(t, "#code=")
    await in_window(t, lambda: t._window.destroy())
    assert (await redeem(client, link)).status == 403


async def test_no_window_at_startup_if_a_phone_is_paired(start, pairing):
    pairing.redeem(pairing.new_code())
    _, t = await start()
    assert await texts(t) == []
    FakeIcon.made.click("Pair a phone")
    await wait_for_text(t, "#code=")


async def test_a_changed_address_warns_once_and_opens_the_qr(start, pairing, tmp_path):
    pairing.redeem(pairing.new_code())
    before = pairing.path.read_bytes()
    saved = tmp_path / "last-address.txt"
    saved.write_text(OLD_ADDRESS)
    _, t = await start(ADDRESS)
    await wait_for_text(t, CHANGED)
    await press(t, "Pair a phone")
    await wait_for_text(t, f"http://{ADDRESS}:")
    assert saved.read_text() == ADDRESS and pairing.path.read_bytes() == before
    await asyncio.to_thread(t.close)  # first: Tk's quit signal is shared by the whole process
    _, again = await start(ADDRESS)
    assert await texts(again) == []


async def test_no_address_warning_without_a_paired_phone(start, tmp_path):
    saved = tmp_path / "last-address.txt"
    saved.write_text(OLD_ADDRESS)
    _, t = await start(ADDRESS)
    await wait_for_text(t, "#code=")
    assert CHANGED not in await texts(t) and saved.read_text() == ADDRESS


async def test_local_leaves_the_saved_address_alone(start, pairing, tmp_path):
    pairing.redeem(pairing.new_code())
    saved = tmp_path / "last-address.txt"
    saved.write_text(OLD_ADDRESS)
    _, t = await start()
    assert await texts(t) == [] and saved.read_text() == OLD_ADDRESS


async def test_a_damaged_phone_list_keeps_the_address_warning_for_later(start, pairing, tmp_path, dialogs):
    pairing.damaged, dialogs.answer = True, False
    saved = tmp_path / "last-address.txt"
    saved.write_text(OLD_ADDRESS)
    _, t = await start(ADDRESS)
    assert await texts(t) == [] and len(dialogs.asked) == 1
    assert saved.read_text() == OLD_ADDRESS


@pytest.mark.parametrize("now, message", [
    ("10.0.0.6", "Your laptop's address changed. If you trust this Wi-Fi, quit Laze and start it again."),
    (None, "Your laptop isn't connected to a network. Connect to Wi-Fi, then try again.")])
async def test_no_qr_that_cannot_work(start, pairing, monkeypatch, dialogs, now, message):
    client, t = await start(ADDRESS)
    link = await wait_for_text(t, "#code=")
    monkeypatch.setattr(tray, "current_ip", lambda: now)
    await press(t, "New QR")  # the same check as Pair a phone
    await wait_for_text(t, message)
    assert not [text for text in await texts(t) if "#code=" in text]
    assert (await redeem(client, link)).status == 403  # the old QR can't be used either
    assert t.error is None and dialogs.errors == []

    monkeypatch.setattr(tray, "current_ip", lambda: ADDRESS)  # back on the same network
    FakeIcon.made.click("Pair a phone")
    await wait_for_text(t, f"http://{ADDRESS}:")


async def test_local_can_pair_without_a_network(start, monkeypatch):
    monkeypatch.setattr(tray, "current_ip", lambda: None)
    _, t = await start()
    await wait_for_text(t, "#code=")


async def test_removing_a_phone_cuts_its_live_connection_at_once(start, pairing, dialogs):
    _, token = pairing.redeem(pairing.new_code())
    _, other_token = pairing.redeem(pairing.new_code())
    server_thread, removed_on = threading.get_ident(), []
    real_remove = pairing.remove
    pairing.remove = lambda number: (removed_on.append(threading.get_ident()), real_remove(number))[1]
    client, t = await start()
    ws, other = await connect(client, token), await connect(client, other_token)
    FakeIcon.made.click("Remove a phone")
    await wait_for_text(t, "Phone 1, paired")

    dialogs.answer = False
    await in_window(t, lambda: remove_button(t, 1).invoke())
    assert len(pairing.phones) == 2 and not ws.closed

    dialogs.answer = True
    t._todo.put(lambda: remove_button(t, 1).invoke())
    began = time.monotonic()
    msg = await ws.receive(timeout=2)
    assert (msg.type, ws.close_code) == (aiohttp.WSMsgType.CLOSE, server.CLOSE_NOT_PAIRED)
    assert time.monotonic() - began < 0.5
    assert removed_on == [server_thread]
    assert [p.number for p in pairing.phones] == [2]
    await other.send_json({"type": "ping"})
    assert (await other.receive_json(timeout=2))["type"] == "pong"
    async with asyncio.timeout(5):
        while [text for text in await texts(t) if "Phone 1" in text]:
            await asyncio.sleep(0.05)
    assert dialogs.errors == []


def remove_button(t, number):
    row = next(w.master for w in widgets(t)
               if w.winfo_class() == "TLabel" and f"Phone {number}," in w.cget("text"))
    return next(w for w in row.winfo_children() if w.winfo_class() == "TButton")


async def test_damaged_list_is_explained_and_moved_only_after_a_yes(start, pairing, tmp_path, dialogs):
    path = tmp_path / "devices.json"
    path.write_text("broken")
    pairing.damaged = True
    dialogs.answer = False
    _, t = await start()
    for item in ("Pair a phone", "Remove a phone"):
        FakeIcon.made.click(item)
        assert await texts(t) == []
    assert len(dialogs.asked) == 3 and str(path) in dialogs.asked[0]
    assert path.read_text() == "broken"

    dialogs.answer = True
    FakeIcon.made.click("Pair a phone")
    await wait_for_text(t, "#code=")
    assert not path.exists()
    assert [f.read_text() for f in tmp_path.glob("devices.damaged-*.json")] == ["broken"]


async def test_open_logs(start, monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(tray.os, "startfile", opened.append, raising=False)
    _, t = await start()
    FakeIcon.made.click("Open logs")
    await in_window(t, lambda: None)
    assert opened == [tmp_path / "laze.log"]


async def test_a_new_version_gives_one_notice_and_a_menu_item(start, monkeypatch):
    opened, answers = [], [None, "1.10.0"]  # nothing new on the first day
    monkeypatch.setattr(tray.os, "startfile", opened.append, raising=False)
    monkeypatch.setattr(tray, "newer_version", lambda: answers.pop(0))
    monkeypatch.setattr(tray, "UPDATE_DELAY_S", 0.3)
    monkeypatch.setattr(tray, "UPDATE_EVERY_S", 0.01)
    _, t = await start()
    icon = FakeIcon.made
    assert not [item for item in icon.menu if "Get Laze" in item.text]
    async with asyncio.timeout(5):
        while not icon.notices:
            await asyncio.sleep(0.02)
    await asyncio.sleep(0.1)
    assert icon.notices == ["Laze 1.10.0 is available"] and icon.menu_updates == 1 and answers == []
    icon.click("Get Laze 1.10.0")
    await in_window(t, lambda: None)
    assert opened == [tray.RELEASE_PAGE]


# --- starting and stopping the whole of Laze

@pytest.fixture
def run_laze(tmp_path, monkeypatch):
    """Run main() on a free port. Returns the errors it showed, once it has fully stopped."""
    with socket.socket() as s:
        s.bind((HOST, 0))
        port = s.getsockname()[1]
    for module in (main, server, tray):
        monkeypatch.setattr(module, "PORT", port)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setattr(main.sys, "argv", ["laze", "--local"])
    monkeypatch.setattr(main, "start_log", lambda folder: folder.mkdir(parents=True, exist_ok=True))
    monkeypatch.setattr(main, "MUTEX", f"Local\\LazeTest{port}")
    errors = []
    monkeypatch.setattr(main, "show_error", errors.append)

    async def create():
        return SimpleNamespace(state=lambda: {"volume": 1})

    monkeypatch.setattr(main.WindowsController, "create", create)

    def run():
        try:
            main.main()
        finally:
            with socket.socket() as s:
                s.bind((HOST, port))  # fails if Laze still holds the port
        return errors

    run.errors, run.port, run.devices = errors, port, tmp_path / "Local" / "Laze" / "devices.json"
    return run


def test_quit_closes_connections_and_frees_the_port(run_laze):
    pairing = Pairing(run_laze.devices)
    _, token = pairing.redeem(pairing.new_code())
    result = {}

    async def phone():
        url = f"http://{HOST}:{run_laze.port}"
        async with aiohttp.ClientSession() as session:
            for _ in range(100):
                try:
                    ws = await session.ws_connect(url + "/ws", origin=url)
                    break
                except aiohttp.ClientConnectorError:
                    await asyncio.sleep(0.05)
            await ws.send_json({"type": "auth", "token": token})
            await ws.receive_json(timeout=2)
            await ws.receive_json(timeout=2)
            FakeIcon.made.click("Quit")
            FakeIcon.made.click("Quit")  # an impatient second click
            await ws.receive(timeout=5)
            result["code"] = ws.close_code

    thread = threading.Thread(target=lambda: asyncio.run(phone()))
    thread.start()
    began = time.monotonic()
    errors = run_laze()
    thread.join(5)
    assert result == {"code": WSCloseCode.GOING_AWAY} and errors == []
    assert time.monotonic() - began < 8


def test_the_address_is_saved_in_the_folder_the_uninstaller_deletes(run_laze, monkeypatch):
    address = "127.0.0.2"  # not the address --local uses, but still only this laptop
    pairing = Pairing(run_laze.devices)
    pairing.redeem(pairing.new_code())
    saved = run_laze.devices.with_name("last-address.txt")
    monkeypatch.setattr(main.sys, "argv", ["laze"])
    monkeypatch.setattr(main, "lan_ip", lambda: address)
    monkeypatch.setattr(tray, "current_ip", lambda: address)

    def quit_once_saved():
        for _ in range(100):
            if saved.exists():
                break
            time.sleep(0.05)
        FakeIcon.made.click("Quit")

    threading.Thread(target=quit_once_saved).start()
    assert run_laze() == [] and saved.read_text() == address


def closed_by_laze(s):
    s.settimeout(3)
    try:
        return s.recv(1) == b""
    except ConnectionResetError:
        return True
    except TimeoutError:
        return False


def test_a_crowd_from_one_address_is_limited_and_silent_ones_are_closed(run_laze, monkeypatch):
    monkeypatch.setattr(main, "REQUEST_LIMIT_S", 1)
    result = {}

    def ask(source):
        with socket.create_connection((HOST, run_laze.port), 2, source_address=(source, 0)) as s:
            s.sendall(b"GET / HTTP/1.1\r\nHost: laze\r\n\r\n")
            return s.recv(12)

    def stranger():
        crowd = []
        try:
            for _ in range(100):
                with suppress(OSError):
                    crowd.append(socket.create_connection((HOST, run_laze.port), 1))
                    break
                time.sleep(0.05)
            crowd += [socket.create_connection((HOST, run_laze.port), 1) for _ in range(main.MAX_PER_ADDRESS)]
            crowd[1].sendall(b"GET / HTTP/1.1\r\nHost:")  # half a request doesn't buy more time
            result["one too many is closed"] = closed_by_laze(crowd[-1])
            result["another address gets in"] = ask("127.0.0.2") == b"HTTP/1.1 200"
            result["silent ones are closed"] = all(closed_by_laze(s) for s in crowd)
            result["then there is room again"] = ask(HOST) == b"HTTP/1.1 200"
        except OSError as exc:
            result["error"] = exc
        finally:
            for s in crowd:
                s.close()
            FakeIcon.made.click("Quit")

    thread = threading.Thread(target=stranger)
    thread.start()
    errors = run_laze()
    thread.join(10)
    assert result == dict.fromkeys(["one too many is closed", "another address gets in",
                                    "silent ones are closed", "then there is room again"], True)
    assert errors == []


def test_connections_lost_while_closing_free_their_place(run_laze, monkeypatch):
    def already_gone(*_):
        raise ConnectionResetError

    monkeypatch.setattr(socket.socket, "shutdown", already_gone)
    replies = []

    def phone():
        try:
            for _ in range(main.MAX_PER_ADDRESS + 5):
                for _ in range(100):
                    with suppress(ConnectionRefusedError, TimeoutError):  # Laze is still starting
                        s = socket.create_connection((HOST, run_laze.port), 1)
                        break
                    time.sleep(0.05)
                with s:
                    s.settimeout(3)
                    s.sendall(b"GET / HTTP/1.1\r\nHost: laze\r\nConnection: close\r\n\r\n")
                    replies.append(s.recv(12))
        except OSError as exc:
            replies.append(exc)
        finally:
            FakeIcon.made.click("Quit")

    thread = threading.Thread(target=phone)
    thread.start()
    errors = run_laze()
    thread.join(10)
    assert replies == [b"HTTP/1.1 200"] * (main.MAX_PER_ADDRESS + 5)
    assert errors == []


def test_connections_cut_off_at_once_do_not_stop_new_ones(run_laze):
    address, result = (HOST, run_laze.port), {}

    def stranger():
        for _ in range(100):
            with suppress(OSError):
                socket.create_connection(address, 1).close()
                break
            time.sleep(0.05)
        try:
            for _ in range(500):
                with socket.socket() as s:
                    s.settimeout(1)
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))  # close = cut off
                    s.connect(address)
            with socket.create_connection(address, 2) as s:
                s.sendall(b"GET / HTTP/1.1\r\nHost: laze\r\n\r\n")
                result["answer"] = s.recv(12)
        except OSError as exc:
            result["answer"] = exc
        finally:
            FakeIcon.made.click("Quit")

    thread = threading.Thread(target=stranger)
    thread.start()
    errors = run_laze()
    thread.join(5)
    assert result == {"answer": b"HTTP/1.1 200"} and errors == []


def test_a_stuck_update_check_does_not_hold_up_quit(run_laze, monkeypatch):
    checking, release = threading.Event(), threading.Event()
    monkeypatch.setattr(tray, "UPDATE_DELAY_S", 0)
    monkeypatch.setattr(tray, "newer_version", lambda: (checking.set(), release.wait(20), "9.0.0")[2])
    threading.Thread(target=lambda: (checking.wait(5), FakeIcon.made.click("Quit"))).start()
    began = time.monotonic()
    try:
        assert run_laze() == [] and checking.is_set()
        assert time.monotonic() - began < 8
    finally:
        release.set()


def test_quit_works_while_a_question_is_open(run_laze, monkeypatch):
    run_laze.devices.parent.mkdir(parents=True)
    run_laze.devices.write_text("broken")
    opened, answer = threading.Event(), threading.Event()

    class Waiting(Dialogs):
        def askyesno(self, *_, **__):
            opened.set()
            answer.wait(20)
            return False

    monkeypatch.setattr(tray, "messagebox", Waiting())
    threading.Thread(target=lambda: (opened.wait(5), FakeIcon.made.click("Quit"))).start()
    try:
        assert run_laze() == []
    finally:
        answer.set()


@pytest.mark.parametrize("problem", ["no icon", "refused", "closes", "never appears", "no windows"])
def test_laze_stops_with_an_error_if_the_tray_fails(run_laze, monkeypatch, problem):
    def fail(*_, **__):
        raise OSError("no tray here")

    if problem == "no icon":
        monkeypatch.setattr(tray.pystray, "Icon", fail)
    elif problem == "refused":
        monkeypatch.setattr(tray, "is_shown", lambda icon: False)
    elif problem == "closes":
        monkeypatch.setattr(FakeIcon, "run", lambda self, setup: setup(self))
    elif problem == "never appears":
        monkeypatch.setattr(tray, "START_LIMIT_S", 0.3)
        monkeypatch.setattr(FakeIcon, "run", lambda self, setup: self.done.wait())
    else:
        monkeypatch.setattr(tray.tk, "Tk", fail)
    with pytest.raises(SystemExit) as stopped:
        run_laze()
    assert stopped.value.code == 1
    assert len(run_laze.errors) == 1


def test_a_second_copy_says_so_and_touches_nothing(run_laze):
    first = main.claim_only_copy()
    try:
        with pytest.raises(SystemExit):
            run_laze()
    finally:
        main.kernel32.CloseHandle(first)
    assert len(run_laze.errors) == 1 and "already running" in run_laze.errors[0]
    assert not run_laze.devices.parent.exists()


def test_the_lock_is_free_again_after_a_crash(run_laze, monkeypatch):
    monkeypatch.setattr(main, "Pairing", lambda _: 1 / 0)
    for _ in range(2):  # the second try must not say that Laze is already running
        with pytest.raises(SystemExit) as stopped:
            run_laze()
        assert stopped.value.code == 1
    assert len(run_laze.errors) == 2 and all("crashed" in error for error in run_laze.errors)


@pytest.mark.parametrize("problem, message", [
    ("port", "already in use"), ("network", "isn't connected"), ("option", "--nope"), ("copy", "couldn't copy")])
def test_every_failed_start_shows_why(run_laze, monkeypatch, problem, message):
    def fail(*_):
        raise OSError("no")

    if problem == "port":
        def taken(app, **_):
            app.close()
            raise OSError(main.errno.EADDRINUSE, "taken")
        monkeypatch.setattr(main.web, "run_app", taken)
    elif problem == "network":
        monkeypatch.setattr(main.sys, "argv", ["laze"])
        monkeypatch.setattr(main.socket, "socket", lambda *_: fail())
    elif problem == "option":
        monkeypatch.setattr(main.sys, "argv", ["laze", "--nope"])
    else:
        monkeypatch.setattr(main, "copy_old_list", fail)
    with pytest.raises((SystemExit, OSError)):
        run_laze()
    assert len(run_laze.errors) == 1 and message in run_laze.errors[0]
