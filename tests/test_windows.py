import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from agent.controllers import ActionFailed, windows
from agent.controllers.windows import Status, WindowsController


class FakeSession:
    def __init__(self, app, status=Status.PLAYING):
        self.source_app_user_model_id = app
        self.status = status
        self.presses = 0
        self.works = True
        self.accepts = True  # False: takes the request, then does nothing
        self.handlers = []
        self.title = "one"
        self.position = timedelta(seconds=60)
        self.updated = datetime.now(UTC)
        self.controls = SimpleNamespace(
            is_next_enabled=True, is_previous_enabled=True, is_playback_position_enabled=True)

    def get_playback_info(self):
        return SimpleNamespace(playback_status=self.status, playback_rate=1.0, controls=self.controls)

    def get_timeline_properties(self):
        return SimpleNamespace(
            position=self.position, last_updated_time=self.updated, end_time=timedelta(seconds=200),
            min_seek_time=timedelta(0), max_seek_time=timedelta(seconds=200))

    async def try_get_media_properties_async(self):
        return SimpleNamespace(title=self.title, artist="someone")

    async def try_skip_next_async(self):
        if self.accepts:
            self.title = "two"
        return self.works

    async def try_skip_previous_async(self):
        if self.accepts:
            self.position, self.updated = timedelta(0), datetime.now(UTC)
        return self.works

    async def try_change_playback_position_async(self, ticks):
        if self.accepts:
            self.position, self.updated = timedelta(microseconds=ticks / 10), datetime.now(UTC)
        return self.works

    def add_timeline_properties_changed(self, handler):
        pass

    def add_media_properties_changed(self, handler):
        self.title_handler = handler

    def add_playback_info_changed(self, handler):
        self.handlers.append(handler)

    async def set(self, status):
        self.status = status
        for handler in self.handlers:
            handler(self, None)
        await asyncio.sleep(0)

    async def try_toggle_play_pause_async(self):
        self.presses += 1
        if self.works and self.accepts:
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

    def add_current_session_changed(self, handler):
        pass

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


def control(manager):
    return WindowsController(manager, SimpleNamespace(state=lambda: (30, False)))


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(windows, "CONFIRM_TIMEOUT_S", 0.15)


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    pressed = []
    monkeypatch.setattr(windows, "press_key", pressed.append)
    return pressed


async def test_second_press_resumes_same_player_after_windows_switches(keys):
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify")
    manager = FakeManager(youtube, spotify)
    laze = control(manager)
    await (await laze.play_pause())
    manager.current = spotify
    await (await laze.play_pause())
    assert (youtube.presses, spotify.presses, youtube.status) == (2, 0, Status.PLAYING)
    assert keys == []


async def test_player_started_after_last_press_is_picked():
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify", Status.PAUSED)
    laze = control(FakeManager(youtube, spotify))
    await (await laze.play_pause())
    await spotify.set(Status.PLAYING)
    await (await laze.play_pause())
    await (await laze.play_pause())
    assert (youtube.presses, spotify.presses) == (1, 2)


async def test_start_counts_even_if_paused_again_before_the_press():
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify", Status.PAUSED)
    laze = control(FakeManager(youtube, spotify))
    await (await laze.play_pause())
    await spotify.set(Status.PLAYING)
    await spotify.set(Status.PAUSED)
    await (await laze.play_pause())
    assert spotify.presses == 1


async def test_track_change_in_another_player_is_not_a_start():
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify")
    laze = control(FakeManager(youtube, spotify))
    await (await laze.play_pause())
    await spotify.set(Status.CHANGING)
    await spotify.set(Status.PLAYING)
    await (await laze.play_pause())
    assert (youtube.presses, spotify.presses) == (2, 0)


async def test_newly_opened_player_is_picked_even_from_the_same_app():
    first, second = FakeSession("Brave"), FakeSession("Brave")
    manager = FakeManager(first)
    laze = control(manager)
    await (await laze.play_pause())
    await manager.open(second)
    await (await laze.play_pause())
    assert (first.presses, second.presses) == (1, 1)


async def test_picks_windows_current_player_after_remembered_one_closes():
    youtube, spotify = FakeSession("Brave"), FakeSession("Spotify")
    manager = FakeManager(youtube, spotify)
    laze = control(manager)
    await (await laze.play_pause())
    manager.current = spotify
    await manager.close(youtube)
    await (await laze.play_pause())
    assert (youtube.presses, spotify.presses) == (1, 1)


async def test_failed_request_is_an_error_and_presses_no_key(keys):
    youtube = FakeSession("Brave")
    youtube.works = False
    laze = control(FakeManager(youtube))
    with pytest.raises(ActionFailed):
        await laze.play_pause()
    assert keys == []


@pytest.mark.parametrize("action, key", [
    ("play_pause", windows.VK_MEDIA_PLAY_PAUSE), ("next", windows.VK_MEDIA_NEXT),
    ("previous", windows.VK_MEDIA_PREVIOUS)])
async def test_media_key_when_no_player_is_listed(keys, action, key):
    with pytest.raises(ActionFailed, match="media key"):
        await getattr(control(FakeManager()), action)()
    assert keys == [key]


async def test_seek_without_a_player_presses_nothing(keys):
    with pytest.raises(ActionFailed):
        await control(FakeManager()).seek_forward(5)
    assert keys == []


ALL = [("play_pause",), ("next",), ("previous",), ("seek_back", 5), ("seek_forward", 10)]


@pytest.mark.parametrize("command", ALL)
async def test_working_action_is_confirmed(command):
    action, *args = command
    await (await getattr(control(FakeManager(FakeSession("Brave"))), action)(*args))


@pytest.mark.parametrize("command", ALL)
async def test_accepted_but_nothing_changed_is_an_error(command, keys):
    action, *args = command
    youtube = FakeSession("Brave")
    youtube.accepts = False
    confirmation = await getattr(control(FakeManager(youtube)), action)(*args)
    with pytest.raises(ActionFailed, match="nothing changed"):
        await confirmation
    assert keys == []


@pytest.mark.parametrize("action, control_name", [
    ("next", "is_next_enabled"), ("previous", "is_previous_enabled"),
    ("seek_forward", "is_playback_position_enabled")])
async def test_unavailable_action_says_so_and_sends_nothing(action, control_name, keys):
    youtube = FakeSession("Brave")
    setattr(youtube.controls, control_name, False)
    laze = control(FakeManager(youtube))
    assert laze.state()[action.split("_")[0]] is False
    with pytest.raises(ActionFailed, match="isn't available"):
        await getattr(laze, action)(*[5] if action == "seek_forward" else [])
    assert (youtube.title, youtube.position, keys) == ("one", timedelta(seconds=60), [])


async def test_two_quick_presses_are_both_confirmed():
    laze = control(FakeManager(FakeSession("Brave")))
    await asyncio.gather(await laze.play_pause(), await laze.play_pause())


async def test_seek_counts_time_since_the_last_report_and_stays_inside_the_video():
    youtube = FakeSession("Brave")
    youtube.updated -= timedelta(seconds=30)  # so playback is really at 90
    laze = control(FakeManager(youtube))
    await (await laze.seek_forward(5))
    assert abs(youtube.position - timedelta(seconds=95)) < timedelta(seconds=1)
    youtube.position = timedelta(seconds=195)
    await (await laze.seek_forward(5))
    assert youtube.position == timedelta(seconds=200)
    youtube.position = timedelta(seconds=4)
    await (await laze.seek_back(5))
    assert youtube.position == timedelta(0)


async def test_quick_skips_add_up_before_windows_reports_them():
    youtube = FakeSession("Brave", Status.PAUSED)
    asked = []

    async def slow(ticks):
        asked.append(ticks / 10_000_000)
        return True

    youtube.try_change_playback_position_async = slow
    laze = control(FakeManager(youtube))
    checks = [asyncio.create_task(await laze.seek_forward(5)) for _ in range(3)]
    checks.append(asyncio.create_task(await laze.seek_back(5)))
    assert asked == [65, 70, 75, 70]
    checks.append(asyncio.create_task(await laze.seek_forward(10)))  # mixed lengths too
    checks.append(asyncio.create_task(await laze.seek_back(10)))
    assert asked[4:] == [80, 70]
    await asyncio.sleep(0.02)
    youtube.position, youtube.updated = timedelta(seconds=70), datetime.now(UTC)
    await asyncio.gather(*checks)
    youtube.position = timedelta(seconds=20)  # moved on the laptop afterwards
    (await laze.seek_forward(5)).close()
    assert asked[-1] == 25


async def test_a_failed_skip_is_not_counted_by_the_next_one():
    youtube = FakeSession("Brave", Status.PAUSED)
    youtube.accepts = False
    laze = control(FakeManager(youtube))
    with pytest.raises(ActionFailed, match="nothing changed"):
        await (await laze.seek_forward(5))
    youtube.accepts = True
    await (await laze.seek_forward(5))
    assert youtube.position == timedelta(seconds=65)


async def test_normal_playback_does_not_look_like_a_skip(monkeypatch):
    monkeypatch.setattr(windows, "CONFIRM_TIMEOUT_S", 0.5)
    youtube = FakeSession("Brave")
    youtube.accepts = False
    info = youtube.get_playback_info
    youtube.get_playback_info = lambda: SimpleNamespace(**vars(info()) | {"playback_rate": 16})
    with pytest.raises(ActionFailed, match="nothing changed"):
        await (await control(FakeManager(youtube)).seek_forward(5))


async def test_a_change_on_the_laptop_is_announced():
    youtube = FakeSession("Brave")
    laze = control(FakeManager(youtube))
    seen = []
    laze.on_change = lambda: seen.append(laze.state()["playing"])
    await youtube.set(Status.PAUSED)
    assert seen[-1] is False


async def test_now_playing():
    youtube = FakeSession("Brave", Status.PAUSED)
    laze = control(FakeManager(youtube))
    await asyncio.sleep(0)
    state = laze.state()
    assert (state["title"], state["artist"]) == ("one", "someone")
    assert (state["position"], state["length"], state["rate"]) == (60, 200, 1)
    youtube.title = "x" * 5000
    youtube.title_handler()
    await asyncio.sleep(0.01)
    assert laze.state()["title"] == "x" * windows.MAX_TEXT


async def test_now_playing_without_a_player_or_a_length():
    assert control(FakeManager()).state()["title"] is None
    live = FakeSession("Brave")
    live.get_timeline_properties = lambda: SimpleNamespace(
        position=timedelta(0), last_updated_time=live.updated, end_time=timedelta(0),
        min_seek_time=timedelta(0), max_seek_time=timedelta(0))
    state = control(FakeManager(live)).state()
    assert (state["position"], state["length"], state["seek"]) == (None, None, False)


async def test_a_slow_old_title_does_not_replace_the_new_one():
    youtube = FakeSession("Brave")
    laze = control(FakeManager(youtube))
    await asyncio.sleep(0)  # the first look-up
    answers = [asyncio.Future(), asyncio.Future()]
    waiting = iter(answers)
    youtube.try_get_media_properties_async = lambda: next(waiting)
    youtube.title_handler()
    await asyncio.sleep(0.01)
    youtube.title_handler()
    await asyncio.sleep(0.01)
    answers[1].set_result(SimpleNamespace(title="new", artist=""))
    await asyncio.sleep(0)
    answers[0].set_result(SimpleNamespace(title="old", artist=""))
    await asyncio.sleep(0.01)
    assert laze.state()["title"] == "new"


async def test_seek_to():
    youtube = FakeSession("Brave")
    laze = control(FakeManager(youtube))
    await (await laze.seek_to(150))
    assert youtube.position == timedelta(seconds=150)
    await (await laze.seek_to(9999))
    assert youtube.position == timedelta(seconds=200)


# --- Windows sometimes has no answer (None) for a moment

@pytest.mark.parametrize("name", ["get_playback_info", "get_timeline_properties"])
@pytest.mark.parametrize("answers", range(8))
async def test_state_survives_no_answer_at_any_point(name, answers):
    youtube = FakeSession("Brave", Status.PAUSED)
    laze = control(FakeManager(youtube))
    await asyncio.sleep(0)
    before = laze.state()
    real, left = getattr(youtube, name), iter(range(answers))
    setattr(youtube, name, lambda: None if next(left, None) is None else real())
    assert laze.state() == before


async def test_play_pause_is_confirmed_despite_no_answer():
    youtube = FakeSession("Brave")
    laze = control(FakeManager(youtube))
    real, calls = youtube.get_playback_info, iter(range(1000))
    youtube.get_playback_info = lambda: real() if next(calls) % 2 else None
    await (await laze.play_pause())
    assert youtube.status == Status.PAUSED


async def test_a_player_with_no_answer_yet_is_picked_up_once_it_answers():
    youtube = FakeSession("Brave")
    real, youtube.get_playback_info = youtube.get_playback_info, lambda: None
    laze = control(FakeManager(youtube))
    seen = []
    laze.on_change = lambda: seen.append(laze.state()["title"])
    assert laze.state()["title"] is None
    youtube.get_playback_info = real
    await youtube.set(Status.PLAYING)
    assert seen and seen[-1] is not None


async def test_a_player_that_closes_without_an_answer_is_dropped():
    youtube = FakeSession("Brave")
    manager = FakeManager(youtube)
    laze = control(manager)
    youtube.get_playback_info = lambda: None
    manager.sessions.clear()
    manager.current = None
    assert laze.state()["title"] is None
