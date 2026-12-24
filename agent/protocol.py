import json

# Each name is a method of the controller. Only set_volume takes a value.
ACTIONS = frozenset({
    "play_pause", "next", "previous", "seek_back", "seek_forward",
    "set_volume", "volume_up", "volume_down", "mute", "unmute",
})
MAX_ID_LENGTH = 64


class InvalidMessage(ValueError):
    pass


def _parse_json(raw: str | bytes) -> dict:
    try:
        msg = json.loads(raw)
    except (ValueError, RecursionError):
        raise InvalidMessage("not valid JSON") from None
    if not isinstance(msg, dict):
        raise InvalidMessage("expected an object")
    return msg


def _require(msg: dict, *fields: str) -> None:
    if msg.keys() != set(fields):
        raise InvalidMessage("expected exactly: " + ", ".join(fields))


def _parse(raw: str | bytes, *fields: str) -> dict:
    msg = _parse_json(raw)
    _require(msg, *fields)
    return msg


def _secret(value: object) -> str:
    # ASCII only, because hmac.compare_digest raises on any other text.
    if not isinstance(value, str) or not value.isascii():
        raise InvalidMessage("invalid secret")
    return value


def parse_pair(raw: bytes) -> str:
    """Return the pairing code."""
    return _secret(_parse(raw, "code")["code"])


def parse_auth(raw: str) -> str:
    """Return the token from a phone's first message."""
    msg = _parse(raw, "type", "token")
    if msg["type"] != "auth":
        raise InvalidMessage("unknown message type")
    return _secret(msg["token"])


def parse_command(raw: str) -> tuple[str, str, tuple[int, ...]]:
    """Return (id, action, arguments), or raise InvalidMessage for anything else."""
    msg = _parse_json(raw)
    action = msg.get("action")
    if not isinstance(action, str) or action not in ACTIONS:
        raise InvalidMessage("unknown action")
    takes_value = action == "set_volume"
    _require(msg, "type", "id", "action", *(["value"] if takes_value else []))
    if msg["type"] != "cmd":
        raise InvalidMessage("unknown message type")
    if not isinstance(msg["id"], str) or not 1 <= len(msg["id"]) <= MAX_ID_LENGTH:
        raise InvalidMessage("invalid id")
    if not takes_value:
        return msg["id"], action, ()
    # type(), not isinstance(): True counts as an int in Python.
    if type(msg["value"]) is not int or not 0 <= msg["value"] <= 100:
        raise InvalidMessage("volume must be a whole number from 0 to 100")
    return msg["id"], action, (msg["value"],)
