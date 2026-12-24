import json

ACTIONS = frozenset({"play_pause"})
MAX_ID_LENGTH = 64


class InvalidMessage(ValueError):
    pass


def _parse(raw: str | bytes, *fields: str) -> dict:
    try:
        msg = json.loads(raw)
    except (ValueError, RecursionError):
        raise InvalidMessage("not valid JSON") from None
    if not isinstance(msg, dict) or msg.keys() != set(fields):
        raise InvalidMessage("expected exactly: " + ", ".join(fields))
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


def parse_command(raw: str) -> tuple[str, str]:
    """Return (id, action), or raise InvalidMessage for anything else."""
    msg = _parse(raw, "type", "id", "action")
    if msg["type"] != "cmd":
        raise InvalidMessage("unknown message type")
    if not isinstance(msg["id"], str) or not 1 <= len(msg["id"]) <= MAX_ID_LENGTH:
        raise InvalidMessage("invalid id")
    if not isinstance(msg["action"], str) or msg["action"] not in ACTIONS:
        raise InvalidMessage("unknown action")
    return msg["id"], msg["action"]
