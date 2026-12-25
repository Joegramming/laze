import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

CODE_LIFETIME_S = 120


class Damaged(Exception):
    """devices.json exists but cannot be trusted, so nobody is paired."""


@dataclass(frozen=True)
class Phone:
    number: int
    token_hash: str
    paired_at: str


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _load(path: Path) -> list[Phone]:
    try:
        entries = json.loads(path.read_bytes())["phones"]
        if not isinstance(entries, list):
            raise ValueError("phones is not a list")
        phones = [Phone(**entry) for entry in entries]
        for phone in phones:
            if type(phone.number) is not int or not re.fullmatch("[0-9a-f]{64}", phone.token_hash):
                raise ValueError("bad entry")
            datetime.fromisoformat(phone.paired_at)
        if len({p.number for p in phones}) != len(phones):
            raise ValueError("duplicate number")
        return phones
    except FileNotFoundError:
        return []
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        raise Damaged(str(exc)) from exc


def copy_old_list(old: Path, new: Path) -> None:
    """Copy the phone list from Laze 1.1's folder, once. Safe to retry if it stops halfway."""
    # The note sits beside the old list, so deleting the new folder can't bring removed phones back.
    done = old.with_name("devices.json.copied")
    if done.exists() or not old.exists():
        return
    if not new.exists():
        new.parent.mkdir(parents=True, exist_ok=True)
        temp = new.with_suffix(".tmp")
        with temp.open("wb") as file:
            file.write(old.read_bytes())  # byte for byte: a damaged list stays damaged
            file.flush()
            os.fsync(file.fileno())  # on disk before the note says so
        os.replace(temp, new)
    done.write_text(f"Laze copied devices.json to {new} and no longer reads this one.\n", encoding="utf-8")


class Pairing:
    def __init__(self, path: Path, clock: Callable[[], float] = time.monotonic) -> None:
        self.path = path
        self.damaged = False
        self.phones: list[Phone] = []
        self._clock = clock
        self._code: str | None = None
        self._expires = 0.0
        try:
            self.phones = _load(path)
        except Damaged:
            self.damaged = True

    def new_code(self) -> str:
        """Make a one-time code. Any earlier code stops working."""
        if self.damaged:
            raise Damaged
        self._code = secrets.token_urlsafe(16)
        self._expires = self._clock() + CODE_LIFETIME_S
        return self._code

    def cancel_code(self, code: str) -> None:
        """Stop a code from working. A newer code is left alone."""
        if self._code == code:
            self._code = None

    def redeem(self, code: str) -> tuple[Phone, str] | None:
        """Swap a valid code for a new phone and its token, once."""
        if (self.damaged or self._code is None or self._clock() >= self._expires
                or not hmac.compare_digest(code, self._code)):
            return None
        self._code = None
        token = secrets.token_urlsafe(32)
        phone = Phone(max((p.number for p in self.phones), default=0) + 1, _hash(token),
                      datetime.now().isoformat(timespec="minutes"))
        self._save([*self.phones, phone])
        return phone, token

    def verify(self, token: str) -> Phone | None:
        token_hash = _hash(token)
        return next((p for p in self.phones
                     if hmac.compare_digest(p.token_hash, token_hash)), None)

    def remove(self, number: int) -> Phone | None:
        phone = next((p for p in self.phones if p.number == number), None)
        if phone:
            self._save([p for p in self.phones if p is not phone])
        return phone

    def set_damaged_file_aside(self) -> Path:
        """Keep the damaged file under another name and start with no phones."""
        aside = self.path.with_name(f"devices.damaged-{datetime.now():%Y%m%d-%H%M%S}.json")
        self.path.rename(aside)  # on Windows this fails rather than overwrite
        self.damaged = False
        return aside

    def _save(self, phones: list[Phone]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Write a full copy, then swap it in, so a crash can't leave half a file.
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({"phones": [asdict(p) for p in phones]}, indent=2))
        os.replace(temp, self.path)
        self.phones = phones
