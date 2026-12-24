import asyncio
import ctypes
from collections import Counter
from dataclasses import dataclass

from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSession as Session,
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
)

VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002


def press_key(vk: int) -> None:
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


@dataclass(eq=False)
class Player:
    session: Session
    app: str
    status: Status


class WindowsController:
    """Create inside the running event loop; all state changes happen on it."""

    def __init__(self, manager: SessionManager) -> None:
        self._loop = asyncio.get_running_loop()
        self._manager = manager
        self._players: list[Player] = []
        self._last: Player | None = None  # the player Laze last controlled
        self._started: Player | None = None  # another that started since then
        manager.add_sessions_changed(
            lambda *_: self._loop.call_soon_threadsafe(self._refresh))
        self._refresh()
        self._started = None  # already playing before Laze ran

    @classmethod
    async def create(cls) -> "WindowsController":
        return cls(await SessionManager.request_async())

    async def play_pause(self) -> None:
        player = self._pick()
        if player is None:
            press_key(VK_MEDIA_PLAY_PAUSE)
            return
        self._last, self._started = player, None
        if not await player.session.try_toggle_play_pause_async():
            raise RuntimeError(f"{player.app} refused play/pause")

    def _pick(self) -> Player | None:
        self._refresh()
        for player in (self._started, self._last):
            if player in self._players:
                return player
        current = self._manager.get_current_session()
        app = current.source_app_user_model_id if current else None
        # Windows' current session never equals its entry in the list, so match by app.
        return max(self._players, default=None,
                   key=lambda p: (p.app == app, p.status == Status.PLAYING))

    def _refresh(self) -> None:
        for player in self._players:
            self._update(player, player.session.get_playback_info().playback_status)
        self._players = [p for p in self._players if p.status != Status.CLOSED]
        # Windows returns new objects for every player on each change, so count per app.
        # shortcut: assumes new players are listed last, fix if two of one app get mixed up
        known = Counter(p.app for p in self._players)
        for session in self._manager.get_sessions():
            app = session.source_app_user_model_id
            if known[app]:
                known[app] -= 1
            else:
                self._watch(Player(session, app, Status.CLOSED))

    def _watch(self, player: Player) -> None:
        def changed(*_) -> None:  # runs on a Windows thread
            status = player.session.get_playback_info().playback_status
            self._loop.call_soon_threadsafe(self._update, player, status)

        self._players.append(player)
        player.session.add_playback_info_changed(changed)
        self._update(player, player.session.get_playback_info().playback_status)

    def _update(self, player: Player, status: Status) -> None:
        if status == Status.CHANGING:  # between tracks, not a new start
            return
        if (status == Status.PLAYING and player.status != Status.PLAYING
                and player is not self._last):
            self._started = player
        player.status = status
