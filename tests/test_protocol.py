import json

import pytest

from agent.protocol import InvalidMessage, parse_auth, parse_command, parse_pair

GOOD = {"type": "cmd", "id": "c-1", "action": "play_pause"}


def test_accepts_play_pause():
    assert parse_command(json.dumps(GOOD)) == ("c-1", "play_pause")


@pytest.mark.parametrize("raw", [
    "", "not json", "[" * 4000, "null", "[]", "{}", '"play_pause"',
    *(json.dumps(GOOD | change) for change in [
        {"action": "shutdown"}, {"action": "PLAY_PAUSE"}, {"action": ["play_pause"]},
        {"action": None}, {"type": "run"}, {"id": ""}, {"id": 1}, {"id": "x" * 65},
        {"command": "calc.exe"},
    ]),
    json.dumps({"type": "cmd", "action": "play_pause"}),
])
def test_refuses_everything_else(raw):
    with pytest.raises(InvalidMessage):
        parse_command(raw)


@pytest.mark.parametrize("raw", [
    "", "null", "{}", '{"type":"auth"}', '{"token":"x"}', '{"type":"cmd","token":"x"}',
    '{"type":"auth","token":null}', '{"type":"auth","token":["x"]}',
    '{"type":"auth","token":"\\ud800"}', '{"type":"auth","token":"x","admin":true}',
])
def test_refuses_bad_auth(raw):
    with pytest.raises(InvalidMessage):
        parse_auth(raw)


@pytest.mark.parametrize("raw", [b"", b"\xff", b"[]", b"{}", b'{"code":1}', b'{"code":"x","n":1}'])
def test_refuses_bad_pairing_request(raw):
    with pytest.raises(InvalidMessage):
        parse_pair(raw)
