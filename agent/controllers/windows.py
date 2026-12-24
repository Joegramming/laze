import ctypes

from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
)

VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002


def press_key(vk: int) -> None:
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


class WindowsController:
    async def play_pause(self) -> None:
        manager = await SessionManager.request_async()
        session = manager.get_current_session()
        if session is None or not await session.try_toggle_play_pause_async():
            press_key(VK_MEDIA_PLAY_PAUSE)
