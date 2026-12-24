from types import SimpleNamespace

import pytest

from agent import server, terminal
from agent.pairing import Pairing
from agent.server import create_app

HOST = "10.0.0.5"


@pytest.fixture
def make_app(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    monkeypatch.setattr(server, "DIST", tmp_path)
    monkeypatch.setattr(terminal.os, "read", lambda *_: b"")
    return lambda: create_app(SimpleNamespace(), Pairing(tmp_path / "devices.json"), HOST)


async def test_qr_at_startup_only_when_nothing_is_paired(make_app, capsys):
    app = make_app()
    terminal.start(app, HOST)
    out = capsys.readouterr().out
    link = next(line for line in out.splitlines() if "#code=" in line)
    assert link.startswith(f"http://{HOST}:8765/#code=")
    assert app[server.PAIRING].redeem(link.split("=")[1])

    terminal.start(make_app(), HOST)
    out = capsys.readouterr().out
    assert "#code=" not in out and "no QR is needed" in out
    assert "Phone 1: paired" in out


async def test_typed_commands(make_app, capsys):
    app = make_app()
    app[server.PAIRING].redeem(app[server.PAIRING].new_code())
    await terminal.run_command(app, HOST, "r 2")
    assert "no phone 2" in capsys.readouterr().out
    await terminal.run_command(app, HOST, "reset")
    assert "Type a command" in capsys.readouterr().out
    await terminal.run_command(app, HOST, " R 1 ")
    assert "removed" in capsys.readouterr().out
    assert app[server.PAIRING].phones == []
    await terminal.run_command(app, HOST, "n")
    assert "#code=" in capsys.readouterr().out


async def test_damaged_file_is_explained_and_only_reset_moves_it(make_app, tmp_path, capsys):
    path = tmp_path / "devices.json"
    path.write_text("broken")
    app = make_app()
    terminal.start(app, HOST)
    out = capsys.readouterr().out
    assert "PROBLEM" in out and str(path) in out and "#code=" not in out
    for line in ("n", "l", "r 1"):
        await terminal.run_command(app, HOST, line)
        assert "PROBLEM" in capsys.readouterr().out
    assert path.read_text() == "broken"
    await terminal.run_command(app, HOST, "reset")
    assert "#code=" in capsys.readouterr().out
    assert not path.exists()
    assert [f.read_text() for f in tmp_path.glob("devices.damaged-*.json")] == ["broken"]
