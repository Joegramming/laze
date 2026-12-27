import asyncio
import ctypes
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSession as Session,
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackInfo as PlaybackInfo,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    GlobalSystemMediaTransportControlsSessionTimelineProperties as Timeline,
)

from agent.controllers import ActionFailed
from agent.controllers.volume import Volume

VK_MEDIA_NEXT = 0xB0
VK_MEDIA_PREVIOUS = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002
VOLUME_STEP = 5
CONFIRM_TIMEOUT_S = 3
MAX_TEXT = 200  # titles come from websites, so they can be any length

# Waits until an accepted request has visibly worked, or raises ActionFailed.
Confirmation = Awaitable[None]


def press_key(vk: int) -> None:
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


@dataclass(eq=False)
class Player:
    session: Session
    app: str
    status: Status
    last_playback: PlaybackInfo
    last_timeline: Timeline
    status_changes: int = 0
    title: str = ""
    artist: str = ""
    seek: tuple[timedelta, float] | None = None  # an unconfirmed skip: target, when sent
    reading: asyncio.Task | None = None  # the newest look-up of the title

    # Around a change Windows can answer None for a moment, so keep its last real answer.
    def playback(self) -> PlaybackInfo:
        self.last_playback = self.session.get_playback_info() or self.last_playback
        return self.last_playback

    def timeline(self) -> Timeline:
        self.last_timeline = self.session.get_timeline_properties() or self.last_timeline
        return self.last_timeline

    def position(self) -> timedelta:
        """Where playback is now. Windows only reports where it was at the last change."""
        timeline = self.timeline()
        position = timeline.position
        info = self.playback()
        if info.playback_status == Status.PLAYING:
            position += (datetime.now(UTC) - timeline.last_updated_time) * (info.playback_rate or 1)
        return max(timeline.min_seek_time, min(position, timeline.max_seek_time))

    def length(self) -> int | None:
        return round(self.timeline().end_time.total_seconds()) or None

    def can_seek(self) -> bool:
        timeline = self.timeline()
        return (self.playback().controls.is_playback_position_enabled
                and timeline.max_seek_time > timeline.min_seek_time)

    async def track(self) -> tuple | None:
        try:
            media = await self.session.try_get_media_properties_async()
        except OSError:  # between tracks
            return None
        return media.title, media.artist, self.timeline().end_time


class WindowsController:
    """Create inside the running event loop; all state changes happen on it."""

    def __init__(self, manager: SessionManager, volume: Volume) -> None:
        self.on_change: Callable[[], None] = lambda: None
        self._volume = volume
        volume.on_change = lambda: self.on_change()
        self._loop = asyncio.get_running_loop()
        self._manager = manager
        self._players: list[Player] = []
        self._last: Player | None = None  # the player Laze last controlled
        self._started: Player | None = None  # another that started since then
        manager.add_sessions_changed(lambda *_: self._from_windows(self._refresh))
        manager.add_current_session_changed(lambda *_: self._from_windows(self._refresh))
        self._refresh()
        self._started = None  # already playing before Laze ran

    @classmethod
    async def create(cls) -> "WindowsController":
        return cls(await SessionManager.request_async(), Volume())

    def state(self) -> dict:
        """What the phone's buttons need to know."""
        player = self._pick()
        controls = player and player.playback().controls
        volume, muted = self._volume.state()
        length = player and player.length()
        return {
            "title": player and player.title,  # None: no player
            "artist": player and player.artist,
            # The phone counts on from here, so no clock is needed on the wire.
            "position": round(player.position().total_seconds(), 1) if length else None,
            "length": length,  # None: a live stream, or not known
            "rate": player and (player.playback().playback_rate or 1),
            "playing": player is not None and player.status == Status.PLAYING,
            # With no player, these two press the media key instead.
            "next": player is None or controls.is_next_enabled,
            "previous": player is None or controls.is_previous_enabled,
            "seek": player is not None and player.can_seek(),
            "volume": volume,
            "muted": muted,
        }

    async def play_pause(self) -> Confirmation:
        player = self._choose(VK_MEDIA_PLAY_PAUSE)
        before = player.status_changes
        self._require(await player.session.try_toggle_play_pause_async())

        async def changed() -> bool:
            self._update(player, player.playback().playback_status)
            return player.status_changes != before

        return self._confirm("Play/pause", changed)

    async def next(self) -> Confirmation:
        player = self._choose(VK_MEDIA_NEXT)
        if not player.playback().controls.is_next_enabled:
            raise ActionFailed("Next isn't available for this video")
        return await self._skip("Next", player, player.session.try_skip_next_async)

    async def previous(self) -> Confirmation:
        player = self._choose(VK_MEDIA_PREVIOUS)
        if not player.playback().controls.is_previous_enabled:
            raise ActionFailed("Previous isn't available for this video")
        return await self._skip("Previous", player, player.session.try_skip_previous_async)

    async def seek_back(self, seconds: int) -> Confirmation:
        return await self._seek(lambda position: position - timedelta(seconds=seconds))

    async def seek_forward(self, seconds: int) -> Confirmation:
        return await self._seek(lambda position: position + timedelta(seconds=seconds))

    async def seek_to(self, seconds: int) -> Confirmation:
        return await self._seek(lambda _: timedelta(seconds=seconds))

    async def set_volume(self, level: int) -> None:
        self._volume.set_level(level)

    async def volume_up(self) -> None:
        self._volume.step(VOLUME_STEP)

    async def volume_down(self) -> None:
        self._volume.step(-VOLUME_STEP)

    async def mute(self) -> None:
        self._volume.set_muted(True)

    async def unmute(self) -> None:
        self._volume.set_muted(False)

    async def _skip(self, name: str, player: Player, request: Callable) -> Confirmation:
        track, position = await player.track(), player.position()
        player.seek = None  # it belongs to the old video
        self._require(await request())

        async def changed() -> bool:
            if player.playback().playback_status == Status.CLOSED:
                return True
            now = await player.track()
            # Previous often restarts the same video instead.
            return (now is not None and now != track
                    or player.position() < position - timedelta(seconds=1))

        return self._confirm(name, changed)

    async def _seek(self, move: Callable[[timedelta], timedelta]) -> Confirmation:
        player = self._choose(None)
        if not player.can_seek():
            raise ActionFailed("Skipping isn't available for this video")
        sent = self._loop.time()
        position = player.position()
        if player.seek and sent - player.seek[1] < CONFIRM_TIMEOUT_S:
            position = player.seek[0]  # not reported yet, and quick taps must add up
        before = player.timeline()
        target = max(before.min_seek_time, min(move(position), before.max_seek_time))
        player.seek = seek = target, sent
        ticks = target // timedelta(microseconds=1) * 10
        try:
            self._require(await player.session.try_change_playback_position_async(ticks))
        except Exception:
            player.seek = None
            raise

        async def changed() -> bool:
            if player.seek is not seek:
                return True  # a newer skip replaced this one, and has its own check
            now = player.timeline()
            rate = player.playback().playback_rate or 1
            played = timedelta(seconds=(self._loop.time() - sent) * rate)
            slack = timedelta(seconds=2)
            fresh = now.last_updated_time != before.last_updated_time or target == position
            if not fresh or not target - slack < now.position < target + played + slack:
                return False
            player.seek = None
            return True

        async def confirm() -> None:
            try:
                await self._confirm("Skipping", changed)
            except ActionFailed:
                player.seek = None
                raise

        return confirm()

    async def _confirm(self, name: str, changed: Callable[[], Awaitable[bool]]) -> None:
        deadline = self._loop.time() + CONFIRM_TIMEOUT_S
        while not await changed():
            if self._loop.time() > deadline:
                raise ActionFailed(f"{name} was sent, but nothing changed")
            await asyncio.sleep(0.1)

    @staticmethod
    def _require(accepted: bool) -> None:
        if not accepted:
            raise ActionFailed("Windows could not do that")

    def _choose(self, media_key: int | None) -> Player:
        """Pick the player to control and remember it."""
        player = self._pick()
        if player is None:
            if media_key is None:
                raise ActionFailed("Nothing is playing, so there's nothing to skip")
            press_key(media_key)
            raise ActionFailed("No player found, so Laze pressed the media key")
        self._last, self._started = player, None
        return player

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

    def _from_windows(self, handle: Callable, *args) -> None:
        """Windows calls on its own threads, so move to the event loop."""
        def run() -> None:
            handle(*args)
            self.on_change()
        self._loop.call_soon_threadsafe(run)

    def _refresh(self) -> None:
        for player in self._players:
            self._update(player, player.playback().playback_status)
        sessions = self._manager.get_sessions()
        listed = {session.source_app_user_model_id for session in sessions}
        # One that closed while Windows had no answer never reports CLOSED, but leaves the list.
        self._players = [p for p in self._players if p.status != Status.CLOSED
                         and (p.app in listed or p.session.get_playback_info())]
        # Windows returns new objects for every player on each change, so count per app.
        # shortcut: assumes new players are listed last, fix if two of one app get mixed up
        known = Counter(p.app for p in self._players)
        for session in sessions:
            app = session.source_app_user_model_id
            if known[app]:
                known[app] -= 1
            else:
                self._watch(session, app)

    def _watch(self, session: Session, app: str) -> None:
        playback, timeline = session.get_playback_info(), session.get_timeline_properties()
        if not playback or not timeline:  # no answer yet: look again when it changes
            session.add_playback_info_changed(lambda *_: self._from_windows(self._refresh))
            return
        player = Player(session, app, Status.CLOSED, playback, timeline)

        def changed(*_) -> None:  # runs on a Windows thread
            info = session.get_playback_info()
            if info:
                self._from_windows(self._update, player, info.playback_status)
            else:
                self._from_windows(self._refresh)

        self._players.append(player)
        player.session.add_playback_info_changed(changed)
        player.session.add_timeline_properties_changed(
            lambda *_: self._from_windows(lambda: None))
        player.session.add_media_properties_changed(
            lambda *_: self._from_windows(self._read_title, player))
        self._read_title(player)
        self._update(player, playback.playback_status)

    def _read_title(self, player: Player) -> None:
        async def read() -> None:
            try:
                media = await player.session.try_get_media_properties_async()
                title, artist = media.title, media.artist
            except OSError:  # between tracks: Windows announces the next one
                title = artist = ""
            if player.reading is asyncio.current_task():  # else a newer look-up has started
                player.title, player.artist = title[:MAX_TEXT], artist[:MAX_TEXT]
                self.on_change()

        player.reading = self._loop.create_task(read())

    def _update(self, player: Player, status: Status) -> None:
        if status == Status.CHANGING:  # between tracks, not a new start
            return
        if (status == Status.PLAYING and player.status != Status.PLAYING
                and player is not self._last):
            self._started = player
        player.status_changes += status != player.status
        player.status = status
