import asyncio
import sys
from collections.abc import Callable
from contextlib import suppress
from ctypes import ArgumentError

sys.coinit_flags = 0  # must precede comtypes: Laze runs no window loop to deliver COM events

from comtypes import COMError
from pycaw.callbacks import AudioEndpointVolumeCallback, MMNotificationClient
from pycaw.pycaw import AudioUtilities

from agent.controllers import ActionFailed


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
    """The laptop's own volume, 0 to 100.

    Create inside the running event loop; all state changes happen on it.
    """

    def __init__(self) -> None:
        self.on_change: Callable[[], None] = lambda: None
        self._loop = asyncio.get_running_loop()
        self._endpoint = None
        self._device_listener = DeviceListener()
        self._device_listener.notify = lambda: self._loop.call_soon_threadsafe(
            self._use_default_device)
        self._devices = AudioUtilities.GetDeviceEnumerator()
        self._devices.RegisterEndpointNotificationCallback(self._device_listener)
        self._use_default_device()

    def state(self) -> tuple[int | None, bool]:
        """Return (level, muted). The level is None when there are no speakers."""
        try:
            try:
                level, muted = self._read()
            except COMError:
                self._pick_default_device()  # no on_change: it would call state() again
                level, muted = self._read()
        except (ActionFailed, COMError):
            return None, False
        return round(level), muted

    def set_level(self, level: int) -> None:
        self._retry(lambda: self._set_level(level))

    def step(self, points: int) -> None:
        self._retry(lambda: self._set_level(
            max(0, min(100, round(self._read()[0]) + points))))

    def set_muted(self, muted: bool) -> None:
        self._retry(lambda: self._set_muted(muted))

    def _retry(self, action: Callable[[], None]) -> None:
        """Run the action. If the device is gone, try once more on the default one."""
        try:
            action()
        except COMError:
            self._use_default_device()
            try:
                action()
            except COMError as exc:
                raise ActionFailed("Couldn't reach your laptop's speakers") from exc

    def _set_level(self, level: int) -> None:
        self._read()  # fails here if there are no speakers
        self._endpoint.SetMasterVolumeLevelScalar(level / 100, None)

    def _set_muted(self, muted: bool) -> None:
        self._read()  # fails here if there are no speakers
        self._endpoint.SetMute(muted, None)

    def _read(self) -> tuple[float, bool]:
        if self._endpoint is None:
            raise ActionFailed("Your laptop has no speakers or headphones")
        return self._endpoint.GetMasterVolumeLevelScalar() * 100, bool(self._endpoint.GetMute())

    def _use_default_device(self) -> None:
        self._pick_default_device()
        self.on_change()

    def _pick_default_device(self) -> None:
        if self._endpoint is not None:
            # COMError: it was unplugged. ArgumentError: comtypes already cleared the listener.
            with suppress(COMError, ArgumentError):
                self._endpoint.UnregisterControlChangeNotify(self._volume_listener)
        # A new one each time: comtypes clears a listener once Windows lets go of it.
        self._volume_listener = VolumeListener()
        self._volume_listener.notify = lambda: self._loop.call_soon_threadsafe(
            lambda: self.on_change())
        try:
            self._endpoint = AudioUtilities.GetSpeakers().EndpointVolume
            self._endpoint.RegisterControlChangeNotify(self._volume_listener)
        except COMError:
            self._endpoint = None
