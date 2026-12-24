import asyncio
from types import SimpleNamespace

import pytest

from agent.controllers import ActionFailed, volume
from agent.controllers.volume import COMError, Volume


class FakeSpeakers:
    def __init__(self, level):
        self.level = level / 100
        self.muted = 0
        self.loudest_heard = 0
        self.listener = None

    def GetMasterVolumeLevelScalar(self):
        return self.level

    def SetMasterVolumeLevelScalar(self, level, _):
        self.level = level
        self._heard()

    def GetMute(self):
        return self.muted

    def SetMute(self, muted, _):
        self.muted = muted
        self._heard()

    def _heard(self):
        if not self.muted:
            self.loudest_heard = max(self.loudest_heard, round(self.level * 100))

    def RegisterControlChangeNotify(self, listener):
        self.listener = listener

    def UnregisterControlChangeNotify(self, _):
        self.listener = None


@pytest.fixture
def speakers():
    return FakeSpeakers(30)


@pytest.fixture
def devices(monkeypatch, speakers):
    devices = SimpleNamespace(current=speakers, RegisterEndpointNotificationCallback=lambda _: None)

    def get_speakers():
        if devices.current is None:
            raise COMError(0, "no device", None)
        return SimpleNamespace(EndpointVolume=devices.current)

    monkeypatch.setattr(volume, "AudioUtilities", SimpleNamespace(
        GetSpeakers=get_speakers, GetDeviceEnumerator=lambda: devices))
    monkeypatch.setattr(volume, "RISE_INTERVAL_S", 0.001)
    return devices


@pytest.fixture
async def laptop(devices):
    return Volume()


async def settle(laptop):
    async with asyncio.timeout(5):
        while laptop._rising:
            await asyncio.sleep(0.001)


async def test_lowering_is_instant(laptop, speakers):
    laptop.set_level(5)
    assert laptop.state() == (5, False)


async def test_raising_goes_one_small_step_at_a_time(laptop, speakers, monkeypatch):
    levels = []
    write = laptop._write
    monkeypatch.setattr(laptop, "_write", lambda level: (levels.append(level), write(level)))
    laptop.set_level(60)
    assert laptop.state() == (30, False)
    await settle(laptop)
    assert levels == pytest.approx(range(31, 61))


async def test_dragging_does_not_speed_up_the_rise(laptop, speakers, monkeypatch):
    monkeypatch.setattr(volume, "RISE_INTERVAL_S", 0.05)
    start = asyncio.get_running_loop().time()
    for target in range(40, 100, 2):
        laptop.set_level(target)
        await asyncio.sleep(0.01)
    elapsed = asyncio.get_running_loop().time() - start
    assert 30 < speakers.level * 100 <= 30 + 20 * elapsed + 1


async def test_quick_taps_add_up_and_a_lower_tap_wins(laptop, speakers):
    for _ in range(3):
        laptop.up()
    await settle(laptop)
    assert laptop.state()[0] == 45
    laptop.up()
    laptop.down()
    await settle(laptop)
    assert laptop.state()[0] == 40


async def test_taps_stay_between_0_and_100(laptop, speakers):
    speakers.level = 0.02
    laptop.down()
    assert laptop.state()[0] == 0
    speakers.level = 0.98
    laptop.up()
    await settle(laptop)
    assert laptop.state()[0] == 100


async def test_rise_stops_when_the_phone_leaves(laptop, speakers):
    laptop.set_level(90)
    await asyncio.sleep(0.01)
    laptop.stop_rise()
    level = speakers.level
    await asyncio.sleep(0.02)
    assert 0.3 <= speakers.level == level < 0.9


@pytest.mark.parametrize("change", [{"level": 0.1}, {"muted": 1}])
async def test_a_change_on_the_laptop_stops_the_rise(laptop, speakers, change):
    laptop.set_level(90)
    await asyncio.sleep(0.01)
    vars(speakers).update(change)
    level = speakers.level
    await settle(laptop)
    assert speakers.level == level


async def test_unmute_fades_in_from_silence(laptop, speakers):
    laptop.mute()
    assert laptop.state() == (30, True)
    speakers.loudest_heard = 0
    laptop.unmute()
    assert (laptop.state(), speakers.loudest_heard) == ((0, False), 0)
    await settle(laptop)
    assert laptop.state() == (30, False)


async def test_muting_during_a_fade_in_keeps_the_level(laptop, speakers):
    laptop.mute()
    laptop.unmute()
    speakers.loudest_heard = 0
    laptop.mute()
    assert (laptop.state(), speakers.loudest_heard) == ((30, True), 0)


async def test_switching_to_headphones_cancels_the_rise(laptop, devices, speakers):
    headphones = FakeSpeakers(20)
    laptop.set_level(90)
    devices.current = headphones
    laptop._use_default_device()
    await asyncio.sleep(0.02)
    assert (speakers.level, laptop.state()) == (0.3, (20, False))
    assert speakers.listener is None and headphones.listener


async def test_no_speakers(laptop, devices):
    devices.current = None
    laptop._use_default_device()
    assert laptop.state() == (None, False)
    for action in (laptop.up, laptop.down, laptop.mute, laptop.unmute):
        with pytest.raises(ActionFailed, match="no speakers"):
            action()


async def test_changes_from_windows_threads_are_announced(laptop, speakers):
    seen = []
    laptop.on_change = lambda: seen.append(laptop.state())
    speakers.level = 0.12
    await asyncio.to_thread(speakers.listener.on_notify)
    await asyncio.sleep(0)
    assert seen == [(12, False)]
