import asyncio
import ctypes
from types import SimpleNamespace

import pytest

from agent.controllers import ActionFailed, volume
from agent.controllers.volume import COMError, Volume


class FakeSpeakers:
    def __init__(self, level):
        self.level = level / 100
        self.muted = 0
        self.listener = None

    def GetMasterVolumeLevelScalar(self):
        return self.level

    def SetMasterVolumeLevelScalar(self, level, _):
        self.level = level

    def GetMute(self):
        return self.muted

    def SetMute(self, muted, _):
        self.muted = muted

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
    return devices


@pytest.fixture
async def laptop(devices):
    return Volume()


async def test_changes_are_instant(laptop):
    laptop.set_level(5)
    assert laptop.state() == (5, False)
    laptop.set_level(60)
    assert laptop.state() == (60, False)


async def test_steps_add_up_and_stay_between_0_and_100(laptop):
    laptop.step(5)
    laptop.step(5)
    assert laptop.state()[0] == 40
    laptop.step(-50)
    assert laptop.state()[0] == 0
    laptop.set_level(98)
    laptop.step(5)
    assert laptop.state()[0] == 100


async def test_mute_keeps_the_level(laptop):
    laptop.set_muted(True)
    assert laptop.state() == (30, True)
    laptop.set_muted(False)
    assert laptop.state() == (30, False)


async def test_follows_a_switch_to_headphones(laptop, devices, speakers):
    headphones = FakeSpeakers(20)
    devices.current = headphones
    laptop._use_default_device()
    laptop.set_level(10)
    assert (speakers.level, headphones.level) == (0.3, 0.1)
    assert speakers.listener is None and headphones.listener


@pytest.mark.parametrize("error", [ctypes.ArgumentError(), COMError(0, "removed", None)])
async def test_a_failed_unregister_does_not_stop_the_switch(laptop, devices, speakers, error):
    def fail(_):
        raise error

    speakers.UnregisterControlChangeNotify = fail
    old_listener = speakers.listener
    devices.current = headphones = FakeSpeakers(20)
    laptop._use_default_device()
    laptop.set_level(10)
    assert (speakers.level, headphones.level) == (0.3, 0.1)
    assert headphones.listener and headphones.listener is not old_listener


def remove(speakers):
    """Make every call fail, like a device Windows has removed."""
    def fail(*_):
        raise COMError(0, "The device has been removed", None)

    for name in ("GetMasterVolumeLevelScalar", "SetMasterVolumeLevelScalar", "GetMute", "SetMute",
                 "UnregisterControlChangeNotify"):
        setattr(speakers, name, fail)


@pytest.mark.parametrize("action, value, expected", [
    ("set_level", 10, (10, False)), ("step", 5, (25, False)), ("set_muted", True, (20, True))])
async def test_an_action_on_a_removed_device_retries_on_the_new_one(
        laptop, devices, speakers, action, value, expected):
    seen = []
    laptop.on_change = lambda: seen.append(True)
    remove(speakers)
    devices.current = FakeSpeakers(20)
    getattr(laptop, action)(value)
    assert laptop.state() == expected
    assert seen  # the phone hears about the new device


@pytest.mark.parametrize("action", ["set_level", "step", "set_muted"])
async def test_an_action_retries_only_once(laptop, devices, speakers, action):
    remove(speakers)
    picks = []
    laptop.on_change = lambda: picks.append(True)
    with pytest.raises(ActionFailed, match="Couldn't reach your laptop's speakers"):
        getattr(laptop, action)(5)
    assert len(picks) == 1


async def test_reading_a_removed_device_moves_to_the_new_one(laptop, devices, speakers):
    remove(speakers)
    laptop.on_change = lambda: pytest.fail("announcing from state() would loop")
    assert laptop.state() == (None, False)
    devices.current = FakeSpeakers(20)
    assert laptop.state() == (20, False)


@pytest.mark.parametrize("trigger", ["state", "_use_default_device"])
async def test_a_device_that_always_fails_does_not_loop(laptop, devices, speakers, monkeypatch, trigger):
    remove(speakers)  # still the default device, so every pick finds it again
    picks = []
    get_speakers = volume.AudioUtilities.GetSpeakers

    def count():
        picks.append(True)
        assert len(picks) < 10, "looping"
        return get_speakers()

    monkeypatch.setattr(volume.AudioUtilities, "GetSpeakers", count)
    laptop.on_change = laptop.state  # as the server does: a change makes it read the state
    getattr(laptop, trigger)()
    for _ in range(20):  # let anything queued on the event loop run
        await asyncio.sleep(0)
    assert len(picks) <= 2


async def test_no_speakers(laptop, devices):
    devices.current = None
    laptop._use_default_device()
    assert laptop.state() == (None, False)
    for action in (laptop.set_level, laptop.step, laptop.set_muted):
        with pytest.raises(ActionFailed, match="no speakers"):
            action(5)


async def test_changes_from_windows_threads_are_announced(laptop, speakers):
    seen = []
    laptop.on_change = lambda: seen.append(laptop.state())
    speakers.level = 0.12
    await asyncio.to_thread(speakers.listener.on_notify)
    await asyncio.sleep(0)
    assert seen == [(12, False)]
