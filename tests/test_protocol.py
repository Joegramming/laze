import json

import pytest

from agent.controllers.windows import WindowsController
from agent.protocol import ACTIONS, LARGEST_VALUE, InvalidMessage, parse_auth, parse_command, parse_pair

GOOD = {"type": "cmd", "id": "c-1", "action": "play_pause"}


SET = {"type": "cmd", "id": "c-1", "action": "set_volume", "value": 40}


@pytest.mark.parametrize("action", ACTIONS - LARGEST_VALUE.keys())
def test_accepts_every_listed_action_and_the_controller_has_it(action):
    assert parse_command(json.dumps(GOOD | {"action": action})) == ("c-1", action, ())
    assert callable(getattr(WindowsController, action))


@pytest.mark.parametrize("action, largest", LARGEST_VALUE.items())
def test_accepts_values_up_to_the_limit(action, largest):
    assert callable(getattr(WindowsController, action))
    for value in (0, 40, largest):
        command = json.dumps(SET | {"action": action, "value": value})
        assert parse_command(command) == ("c-1", action, (value,))
    with pytest.raises(InvalidMessage):
        parse_command(json.dumps(SET | {"action": action, "value": largest + 1}))


@pytest.mark.parametrize("raw", [
    *(json.dumps(SET | {"value": v}) for v in (-1, 101, 40.0, 1e999, float("nan"), "40", True, None, [40])),
    json.dumps(GOOD | {"action": "set_volume"}),
    json.dumps(GOOD | {"action": "seek_to"}),
    json.dumps(SET | {"action": "seek_to", "value": -1}),
    json.dumps(GOOD | {"value": 40}),
])
def test_refuses_bad_values(raw):
    with pytest.raises(InvalidMessage):
        parse_command(raw)


@pytest.mark.parametrize("raw", [
    "", "not json", "[" * 4000, "null", "[]", "{}", '"play_pause"',
    *(json.dumps(GOOD | change) for change in [
        {"action": "shutdown"}, {"action": "PLAY_PAUSE"}, {"action": ["play_pause"]},
        {"action": None}, {"action": "state"}, {"action": "on_change"}, {"action": "__init__"}, {"type": "run"}, {"id": ""}, {"id": 1}, {"id": "x" * 65},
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
