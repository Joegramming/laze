import json
from typing import NamedTuple

# Each name is a method of the controller.
ACTIONS = frozenset({
    "play_pause", "next", "previous", "seek_back", "seek_forward", "seek_to",
    "set_volume", "volume_up", "volume_down", "mute", "unmute",
})
# These take a whole number from 0 up to this. The rest take nothing.
LARGEST_VALUE = {"set_volume": 100, "seek_to": 24 * 60 * 60}  # percent, seconds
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


class Command(NamedTuple):
    id: str
    action: str
    args: tuple[int, ...]
    sent: float  # when it was tapped, on the laptop's clock as the phone knows it


def parse_message(raw: str) -> Command | None:
    """Return a command, or None for a ping. Raise InvalidMessage for anything else."""
    msg = _parse_json(raw)
    if msg == {"type": "ping"}:
        return None
    action = msg.get("action")
    if not isinstance(action, str) or action not in ACTIONS:
        raise InvalidMessage("unknown action")
    largest = LARGEST_VALUE.get(action)
    _require(msg, "type", "id", "action", "sent", *(["value"] if largest else []))
    if msg["type"] != "cmd":
        raise InvalidMessage("unknown message type")
    if not isinstance(msg["id"], str) or not 1 <= len(msg["id"]) <= MAX_ID_LENGTH:
        raise InvalidMessage("invalid id")
    # type(), not isinstance(): True counts as an int in Python.
    if type(msg["sent"]) not in (int, float):
        raise InvalidMessage("sent must be a number")
    if largest is None:
        return Command(msg["id"], action, (), msg["sent"])
    if type(msg["value"]) is not int or not 0 <= msg["value"] <= largest:
        raise InvalidMessage(f"value must be a whole number from 0 to {largest}")
    return Command(msg["id"], action, (msg["value"],), msg["sent"])
