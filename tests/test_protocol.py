import json

import pytest

from agent.protocol import InvalidMessage, parse_command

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
