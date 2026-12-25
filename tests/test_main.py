import logging
import runpy

import pytest

from agent import main
from agent.pairing import Pairing


@pytest.fixture
def root_log():
    """Put the root logger back as pytest had it."""
    root = logging.getLogger()
    level = root.level
    yield root
    for handler in root.handlers:
        handler.close()
    root.setLevel(level)
    logging.getLogger("agent").setLevel(logging.NOTSET)


def test_start_copies_the_old_list_and_logs_to_the_new_folder(tmp_path, monkeypatch, root_log):
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setattr(main.sys, "argv", ["laze", "--local"])
    monkeypatch.setattr(root_log, "handlers", [])  # start_log adds its own only if there are none
    old = Pairing(tmp_path / "Roaming" / "Laze" / "devices.json")
    _, token = old.redeem(old.new_code())
    monkeypatch.setattr(main.web, "run_app", lambda app, **_: app.close())  # don't open the port

    # Not the real lock: the tests must also work while Laze is running.
    class Lock:
        def CreateMutexW(*_): return 1
        def CloseHandle(*_): pass

    monkeypatch.setattr(main.ctypes, "WinDLL", lambda *_, **__: Lock)
    monkeypatch.delitem(main.sys.modules, "agent.main")
    exits = []
    monkeypatch.setattr(main.os, "_exit", exits.append)
    runpy.run_module("agent.main", run_name="__main__")  # as agent.start does
    assert exits == [0]  # at once: Python's own clean-up can crash

    folder = tmp_path / "Local" / "Laze"
    assert Pairing(folder / "devices.json").verify(token)
    text = (folder / "laze.log").read_text()
    assert main.__version__ in text and token not in text
