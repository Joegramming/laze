"""Look on GitHub for a newer Laze. It only looks: nothing is downloaded or installed."""
import json
import logging
import re
import urllib.request

from agent import __version__

LATEST = "https://api.github.com/repos/Joegramming/laze/releases/latest"  # never a draft or prerelease
RELEASE_PAGE = "https://github.com/Joegramming/laze/releases/latest"  # fixed: never an address from the reply
LIMIT_S = 10
MAX_REPLY = 1_000_000

log = logging.getLogger(__name__)


def as_numbers(version: str) -> tuple[int, ...]:
    """'v1.10' becomes (1, 10, 0), which is higher than (1, 9, 0). Anything else is a ValueError."""
    match = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})(?:\.(\d{1,6}))?", version)
    if not match:
        raise ValueError("not a version number")
    return tuple(int(part or 0) for part in match.groups())


def newer_version() -> str | None:
    """The latest version if it is newer than this one. None if it isn't, or if GitHub gave no good answer."""
    try:
        with urllib.request.urlopen(LATEST, timeout=LIMIT_S) as reply:
            latest = as_numbers(json.loads(reply.read(MAX_REPLY))["tag_name"])
        return ".".join(map(str, latest)) if latest > as_numbers(__version__) else None
    except Exception as exc:  # offline, rate limited, nonsense: try again tomorrow
        log.info("couldn't check for updates: %s", type(exc).__name__)
        return None
