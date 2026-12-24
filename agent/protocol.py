import json

ACTIONS = frozenset({"play_pause"})
MAX_ID_LENGTH = 64


class InvalidMessage(ValueError):
    pass


def parse_command(raw: str) -> tuple[str, str]:
    """Return (id, action), or raise InvalidMessage for anything else."""
    try:
        msg = json.loads(raw)
    except (ValueError, RecursionError):
        raise InvalidMessage("not valid JSON") from None
    if not isinstance(msg, dict) or msg.keys() != {"type", "id", "action"}:
        raise InvalidMessage("expected exactly: type, id, action")
    if msg["type"] != "cmd":
        raise InvalidMessage("unknown message type")
    if not isinstance(msg["id"], str) or not 1 <= len(msg["id"]) <= MAX_ID_LENGTH:
        raise InvalidMessage("invalid id")
    if not isinstance(msg["action"], str) or msg["action"] not in ACTIONS:
        raise InvalidMessage("unknown action")
    return msg["id"], msg["action"]
