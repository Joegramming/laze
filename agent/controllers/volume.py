import asyncio
import logging
import sys
from collections.abc import Callable
from contextlib import suppress

sys.coinit_flags = 0  # must precede comtypes: Laze runs no window loop to deliver COM events

from comtypes import COMError
from pycaw.callbacks import AudioEndpointVolumeCallback, MMNotificationClient
from pycaw.pycaw import AudioUtilities

from agent.controllers import ActionFailed

RISE_STEP = 1
RISE_INTERVAL_S = 0.05  # with RISE_STEP, at most 20 points a second
TAP_STEP = 5

log = logging.getLogger(__name__)


class VolumeListener(AudioEndpointVolumeCallback):
    notify: Callable[[], None]

    def on_notify(self, *_) -> None:
        self.notify()


class DeviceListener(MMNotificationClient):
    notify: Callable[[], None]

    def on_default_device_changed(self, flow, flow_id, role, *_) -> None:
        if (flow, role) == ("eRender", "eMultimedia"):
            self.notify()


class Volume:
    """The laptop's own volume, 0 to 100. Lowers at once but only rises slowly.

    Create inside the running event loop; all state changes happen on it.
    """

    def __init__(self) -> None:
        self.on_change: Callable[[], None] = lambda: None
        self._loop = asyncio.get_running_loop()
        self._endpoint = None
        self._rising: asyncio.Task | None = None
        self._target = 0
        self._volume_listener = VolumeListener()
        self._volume_listener.notify = lambda: self._loop.call_soon_threadsafe(
            lambda: self.on_change())
        self._device_listener = DeviceListener()
        self._device_listener.notify = lambda: self._loop.call_soon_threadsafe(
            self._use_default_device)
        self._devices = AudioUtilities.GetDeviceEnumerator()
        self._devices.RegisterEndpointNotificationCallback(self._device_listener)
        self._use_default_device()

    def state(self) -> tuple[int | None, bool]:
        """Return (level, muted). The level is None when there are no speakers."""
        try:
            level, muted = self._read()
        except (ActionFailed, COMError):
            return None, False
        return round(level), muted

    def set_level(self, target: int) -> None:
        if target <= self._read()[0]:
            self.stop_rise()
            self._write(target)
            return
        self._target = target
        if self._rising is None:
            self._rising = self._loop.create_task(self._rise())

    def up(self) -> None:
        # Quick taps add up, instead of each starting from a level still rising.
        level = self._target if self._rising else round(self._read()[0])
        self.set_level(min(100, level + TAP_STEP))

    def down(self) -> None:
        self.set_level(max(0, round(self._read()[0]) - TAP_STEP))

    def mute(self) -> None:
        self._read()  # fails here if there are no speakers
        self._endpoint.SetMute(1, None)
        if self._rising:
            # Silent now, so finish the rise: otherwise a cut-short fade-in loses the level.
            self.stop_rise()
            self._write(self._target)

    def unmute(self) -> None:
        level, muted = self._read()
        if not muted:
            return
        target = self._target if self._rising else round(level)
        self.stop_rise()
        self._write(0)
        self._endpoint.SetMute(0, None)
        self.set_level(target)

    def stop_rise(self) -> None:
        if self._rising:
            self._rising.cancel()
            self._rising = None

    async def _rise(self) -> None:
        try:
            level, muted = self._read()
            wanted = level
            while wanted < self._target:
                await asyncio.sleep(RISE_INTERVAL_S)
                now, muted_now = self._read()
                if abs(now - level) > 1.5 or muted_now != muted:
                    break  # someone changed it on the laptop, so they win
                wanted = min(self._target, wanted + RISE_STEP)
                self._write(wanted)
                level = self._read()[0]  # some devices round to coarser steps
        except (ActionFailed, COMError):
            log.exception("raising the volume stopped")
        self._rising = None  # not reached when cancelled: stop_rise does it

    def _read(self) -> tuple[float, bool]:
        if self._endpoint is None:
            raise ActionFailed("Your laptop has no speakers or headphones")
        return self._endpoint.GetMasterVolumeLevelScalar() * 100, bool(self._endpoint.GetMute())

    def _write(self, level: float) -> None:
        self._endpoint.SetMasterVolumeLevelScalar(level / 100, None)

    def _use_default_device(self) -> None:
        self.stop_rise()  # the new device has its own level
        if self._endpoint is not None:
            with suppress(COMError):  # it may have been unplugged
                self._endpoint.UnregisterControlChangeNotify(self._volume_listener)
        try:
            self._endpoint = AudioUtilities.GetSpeakers().EndpointVolume
            self._endpoint.RegisterControlChangeNotify(self._volume_listener)
        except COMError:
            self._endpoint = None
        self.on_change()
