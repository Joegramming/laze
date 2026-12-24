import asyncio
from types import SimpleNamespace

import pytest

from agent.controllers import windows
from agent.controllers.windows import Status, WindowsController


class FakeSession:
    def __init__(self, app, status=Status.PLAYING):
        self.source_app_user_model_id = app
        self.status = status
        self.presses = 0
        self.works = True
        self.handlers = []

    def get_playback_info(self):
        return SimpleNamespace(playback_status=self.status)

    def add_playback_info_changed(self, handler):
        self.handlers.append(handler)

    async def set(self, status):
        self.status = status
        for handler in self.handlers:
            handler(self, None)
        await asyncio.sleep(0)

    async def try_toggle_play_pause_async(self):
        self.presses += 1
        if self.works:
            await self.set(Status.PAUSED if self.status == Status.PLAYING else Status.PLAYING)
        return self.works


class Reissued:
    """Windows returns a new, unequal object for the same player."""
    def __init__(self, session):
        self._session = session

    def __getattr__(self, name):
        return getattr(self._session, name)


class FakeManager:
    def __init__(self, *sessions):
        self.sessions = list(sessions)
        self.current = sessions[0] if sessions else None

    def get_sessions(self):
        return [Reissued(s) for s in self.sessions]

    def get_current_session(self):
        return self.current and Reissued(self.current)

    def add_sessions_changed(self, handler):
        self.handler = handler

    async def open(self, session):
        self.sessions.append(session)
        self.handler()
        await asyncio.sleep(0)

    async def close(self, session):
        self.sessions.remove(session)
        await session.set(Status.CLOSED)
        self.handler()
        await asyncio.sleep(0)


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    pressed = []
    monkeypatch.setattr(windows, "press_key", pressed.append)
    return pressed


async def test_second_press_resumes_same_player_after_windows_switches(keys):
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify")
    manager = FakeManager(youtube, spotify)
    laze = WindowsController(manager)
    await laze.play_pause()
    manager.current = spotify
    await laze.play_pause()
    assert (youtube.presses, spotify.presses, youtube.status) == (2, 0, Status.PLAYING)
    assert keys == []


async def test_player_started_after_last_press_is_picked():
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify", Status.PAUSED)
    laze = WindowsController(FakeManager(youtube, spotify))
    await laze.play_pause()
    await spotify.set(Status.PLAYING)
    await laze.play_pause()
    await laze.play_pause()
    assert (youtube.presses, spotify.presses) == (1, 2)


async def test_start_counts_even_if_paused_again_before_the_press():
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify", Status.PAUSED)
    laze = WindowsController(FakeManager(youtube, spotify))
    await laze.play_pause()
    await spotify.set(Status.PLAYING)
    await spotify.set(Status.PAUSED)
    await laze.play_pause()
    assert spotify.presses == 1


async def test_track_change_in_another_player_is_not_a_start():
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify")
    laze = WindowsController(FakeManager(youtube, spotify))
    await laze.play_pause()
    await spotify.set(Status.CHANGING)
    await spotify.set(Status.PLAYING)
    await laze.play_pause()
    assert (youtube.presses, spotify.presses) == (2, 0)


async def test_newly_opened_player_is_picked_even_from_the_same_app():
    first, second = FakeSession("Brave"), FakeSession("Brave")
    manager = FakeManager(first)
    laze = WindowsController(manager)
    await laze.play_pause()
    await manager.open(second)
    await laze.play_pause()
    assert (first.presses, second.presses) == (1, 1)


async def test_picks_windows_current_player_after_remembered_one_closes():
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify")
    manager = FakeManager(youtube, spotify)
    laze = WindowsController(manager)
    await laze.play_pause()
    manager.current = spotify
    await manager.close(youtube)
    await laze.play_pause()
    assert (youtube.presses, spotify.presses) == (1, 1)


async def test_failed_request_is_an_error_and_presses_no_key(keys):
    youtube = FakeSession("Brave")
    youtube.works = False
    laze = WindowsController(FakeManager(youtube))
    with pytest.raises(RuntimeError):
        await laze.play_pause()
    assert keys == []


async def test_media_key_when_no_player_is_listed(keys):
    await WindowsController(FakeManager()).play_pause()
    assert keys == [windows.VK_MEDIA_PLAY_PAUSE]
