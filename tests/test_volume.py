import asyncio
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
