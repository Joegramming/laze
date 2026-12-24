# Couch Remote: system design

> **This is the original plan, kept for history.** "Couch Remote" is Laze's old
> name, and much of this changed while building it, including pairing, tokens
> and the firewall setup. To use Laze, follow [README.md](README.md). For what
> changed, see [CLAUDE.md](CLAUDE.md).

Dec 15, 2026

## Overview

Couch Remote is one program on the laptop that serves a remote-control web page to your phone over Wi-Fi. There is no native mobile app and no .msi: the phone opens a page, the page sends commands over a WebSocket, and the laptop presses the right media keys or calls the OS media API.

**Goals**

- Play/pause, next, previous, seek, volume and mute from the phone, with under 100 ms of lag on home Wi-Fi.
- Pair once by scanning a QR code; after that, open the home-screen shortcut and it just works.
- Show what is playing (title, app, play state, volume) and keep it in sync both ways.
- Only paired phones can control the laptop, even on a shared Wi-Fi.

**Non-goals (for v1)**

- Screen mirroring or full remote desktop.
- Control from outside the home network.
- iOS or a Play Store app.

**How IoT-ish is it?** It is a classic LAN client–server app, but it uses four IoT patterns you'll meet again: *discovery* (how the phone finds the laptop), *pairing* (proving the phone belongs), a *command channel* (phone → laptop) and a *state channel* (laptop → phone, like a device shadow or MQTT telemetry). The laptop plays the role of the "device"; the phone is the controller.

## High-level architecture

There are two programs and one connection. The phone runs a web page, and the laptop runs the agent. A single WebSocket on port 8765 carries commands one way and state the other.

*Diagram: Every command goes through one controller to the OS (Couch Remote architecture · phone, agent, OS APIs)*

Phone (Chrome)\
Laptop: CouchRemote agent (Python)\
WebSocket :8765\
cmd ↔ state\
socket.ts · token, reconnect\
Remote UI · React + Vite\
server.py (aiohttp) · static UI · /api/pair · /ws\
Tray · pair QR · revoke phones\
Pairing/auth · codes, tokens · devices.json\
Hub · connected phones · broadcast state\
MediaController · windows.py · linux.py\
SMTC · play / skip · now playing\
pycaw · volume · mute\
SendInput · media keys · fallback

Read it top to bottom. The phone's socket talks only to `server.py`. The hub tracks connected phones, and only `MediaController` touches Windows, through SMTC, pycaw or simulated media keys. Swap `windows.py` for `linux.py` and nothing above it changes. Pairing is a one-off HTTP call (`/api/pair`) on the same server.

## Pairing and connection flow

Pairing happens once per phone; every later visit goes straight to step 6.

1. The agent starts, finds its LAN IP (the interface with the default route) and shows a tray icon.
2. You click **Pair a phone** in the tray. The agent makes a 6-digit code valid for 2 minutes and shows a QR of `http://192.168.1.23:8765/pair#code=482915`.
3. You scan it with the phone camera. Chrome opens the page; `Pair.tsx` reads the code from the URL fragment.
4. The phone POSTs `/api/pair` with the code and a device name ("My phone").
5. The agent checks the code, burns it, creates a device token, stores its hash and returns the token. The phone saves it in `localStorage` and you tap *Add to Home screen*.
6. The phone opens `/ws?token=…`. The agent verifies the token, registers the socket in the hub and sends `hello` with the full state.
7. From then on: taps send `cmd` → the controller acts → the OS change event fires → the hub broadcasts `state` to every connected phone.

## Host agent: modules and layout

The agent is one async Python process. Python fits here because the Windows media and audio APIs have mature bindings (pywinrt, pycaw), and PyInstaller turns it into a single .exe later.

```
couch-remote/
  agent/
    main.py            # entry: load config, start server + tray
    config.py          # port, paths (%APPDATA%/CouchRemote), log level
    server.py          # aiohttp app: static files, /api routes, /ws
    protocol.py        # message schemas + validation (pydantic)
    pairing.py         # one-time codes, QR payload, code expiry
    auth.py            # device tokens: issue, hash, verify, revoke
    hub.py             # connected clients, broadcast state
    state.py           # PlayerState dataclass, diffing
    controllers/
      base.py          # MediaController interface
      windows.py       # SMTC + SendInput + pycaw
      linux.py         # MPRIS (dbus-next) + wpctl/pactl
    tray.py            # pystray icon: show QR, list/revoke devices, quit
  web/                 # React + Vite phone UI, built to web/dist
  build/
    couch-remote.spec  # PyInstaller spec, bundles web/dist
```

**Controller interface.** Everything above `controllers/` talks to this, never to Windows or Linux directly:

```python
class MediaController(Protocol):
    async def play_pause(self) -> None: ...
    async def next(self) -> None: ...
    async def previous(self) -> None: ...
    async def seek(self, delta_s: int) -> None: ...
    async def set_volume(self, level: float) -> None: ...   # 0.0–1.0
    async def step_volume(self, delta: float) -> None: ...
    async def toggle_mute(self) -> None: ...
    async def get_state(self) -> PlayerState: ...
    def on_change(self, cb: Callable[[PlayerState], None]) -> None: ...
```

```python
@dataclass
class PlayerState:
    status: Literal["playing", "paused", "stopped", "none"]
    title: str | None
    artist: str | None
    app: str | None          # e.g. "chrome.exe"
    position_s: float | None
    duration_s: float | None
    volume: float            # 0.0–1.0
    muted: bool
```

**Threads.** The asyncio loop runs the server, hub and controller. pystray blocks, so the tray runs in its own thread and hands actions to the loop with `asyncio.run_coroutine_threadsafe`. pycaw uses COM, so call `CoInitialize()` in whichever thread touches it (simplest: one dedicated audio thread behind an `asyncio.Queue`).

**Change events.** The controller pushes a new `PlayerState` whenever the OS reports a change (SMTC events, a pycaw volume callback, an MPRIS signal). `hub.py` diffs it against the last state and broadcasts only if something changed. A 1-second poll is the fallback for anything that doesn't fire events, such as playback position.

## Protocol

HTTP handles the one-off calls (pairing, health check). A single WebSocket carries everything live: commands from the phone, state from the laptop. The agent listens on a fixed port, **8765**, so the phone's shortcut URL never changes.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/` | none | Serves the phone UI (web/dist) |
| GET | `/api/health` | none | `{ "ok": true, "name": "my-laptop", "version": "0.1.0" }` |
| POST | `/api/pair` | pairing code | Body `{ code, deviceName }` → `{ token, deviceId }` |
| GET | `/ws?token=…` | device token | Upgrades to the WebSocket |

**Phone → laptop** (every message has an `id` so the laptop can ack it):

```json
{ "type": "cmd", "id": "c-17", "action": "play_pause" }
{ "type": "cmd", "id": "c-18", "action": "seek", "value": 10 }
{ "type": "cmd", "id": "c-19", "action": "set_volume", "value": 0.35 }
{ "type": "ping" }
```

Actions: `play_pause`, `next`, `previous`, `seek` (seconds, ±), `set_volume` (0–1), `volume_step` (±0.05), `mute`.

**Laptop → phone:**

```json
{ "type": "hello", "host": "my-laptop", "state": { "status": "playing", "title": "…", "app": "chrome.exe", "volume": 0.42, "muted": false } }
{ "type": "state", "state": { "status": "paused" } }
{ "type": "ack", "id": "c-17" }
{ "type": "error", "id": "c-18", "code": "unsupported", "message": "This player can't seek" }
{ "type": "pong" }
```

`hello` carries the full state right after connecting; later `state` messages carry only the fields that changed. The phone merges them into its copy, which is the same idea as a device shadow in IoT.

**Rules**

- The laptop validates every message against `protocol.py`; anything unknown gets an `error`, never a crash.
- Volume slider drags are throttled on the phone to about 20 messages per second, and the laptop applies only the latest value.
- The phone sends `ping` every 20 s; the laptop drops a socket that is silent for 60 s.

## OS control adapters

On Windows the primary path is the System Media Transport Controls (SMTC) API, the same thing that powers the media flyout above the volume slider. Chrome and Edge register YouTube there, so the agent can target the session directly and read what's playing. Simulated media keys are the fallback.

| Action | Windows (`controllers/windows.py`) | Linux (`controllers/linux.py`) |
| --- | --- | --- |
| Play / pause | SMTC `try_toggle_play_pause_async()`; fallback `SendInput` VK `0xB3` | MPRIS `PlayPause()` |
| Next / previous | SMTC `try_skip_next_async()` / `try_skip_previous_async()`; fallback VK `0xB0` / `0xB1` | MPRIS `Next()` / `Previous()` |
| Seek ± | SMTC `try_change_playback_position_async()` (100 ns ticks) if the session allows it | MPRIS `Seek(offset_µs)` |
| Volume set / step | pycaw `SetMasterVolumeLevelScalar()` | `wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.35` |
| Mute | pycaw `SetMute()`; fallback VK `0xAD` | `wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle` |
| Now playing | SMTC `try_get_media_properties_async()`, `get_playback_info()`, `get_timeline_properties()` | MPRIS `Metadata`, `PlaybackStatus`, `Position` |
| Change events | SMTC `media_properties_changed`, `playback_info_changed`, `current_session_changed`; pycaw volume callback | D-Bus `PropertiesChanged` signal |

**Windows libraries:** `winrt-Windows.Media.Control` (pywinrt) for SMTC, `pycaw` + `comtypes` for audio, `ctypes` for `SendInput`.

**Linux libraries:** `dbus-next` for MPRIS, `wpctl` (PipeWire) or `pactl` (PulseAudio) for volume.

**Which session?** SMTC can hold several sessions (YouTube in Chrome, Spotify). v1 uses `get_current_session()`, the one Windows itself would control. Later, the phone can list sessions and pick one.

**Seek caveat.** Check `get_playback_info().controls.is_playback_position_enabled` first. If the browser doesn't allow seeking through SMTC, return `error: unsupported`. Sending YouTube's arrow keys only works when the browser window has focus, so treat that as an opt-in hack, not the default.

## Phone client

The phone UI is a small React + Vite app, built to `web/dist` and served by the agent. It is one screen: now-playing card, big play/pause, prev/next, ±10 s seek, a volume slider and mute.

```
web/src/
  main.tsx
  App.tsx              # routes: /pair or the remote
  pages/Pair.tsx       # reads #code from the URL, POSTs /api/pair
  pages/Remote.tsx     # the control screen
  lib/socket.ts        # WebSocket wrapper: connect, send, reconnect
  lib/store.ts         # PlayerState copy, merges partial updates
  components/          # NowPlaying, Transport, VolumeSlider
```

**Connection lifecycle (`socket.ts`)**

1. On load, read the token from `localStorage`. None → show "Scan the QR on your laptop".
2. Open `ws://<host>:8765/ws?token=…`. On `hello`, replace the local state.
3. On close, retry with backoff: 0.5 s, 1 s, 2 s, 4 s, capped at 8 s, with a "Reconnecting…" banner.
4. Android pauses background tabs, so on `visibilitychange` → visible, reconnect at once instead of waiting.
5. A `4401` close code means the token was revoked: clear it and go back to the pair screen.

**Feel.** Buttons update the UI optimistically (play icon flips at once) and roll back if an `error` comes back. Add `navigator.vibrate(10)` on each tap so it feels like a physical remote.

**Home-screen shortcut.** Over plain `http://192.168.x.x`, Chrome won't install a full PWA (service workers need HTTPS), but *Add to Home screen* still makes a shortcut that opens the page. Add a web manifest anyway for the icon and name.

## Security model

The threat is anyone else on the same Wi-Fi (housemates, guests, a café network) sending commands to the laptop. Pairing tokens stop that. Traffic is plain HTTP on the LAN in v1, which is acceptable for media keys but not for anything more powerful.

- **Pairing code:** 6 digits from `secrets`, valid for 2 minutes, single use, shown only in the tray QR. After 5 wrong attempts, pairing locks for 1 minute.
- **Device token:** 32 random bytes, base64url. The laptop stores only its SHA-256 hash in `devices.json` with name, created and last-seen times.
- **Every WebSocket** must present a valid token or it is closed with code 4401.
- **Network:** bind to `0.0.0.0`, but reject requests whose source IP isn't private (10/8, 172.16/12, 192.168/16).
- **Revoke:** the tray lists paired phones; removing one deletes its hash and closes its socket.
- **Scope:** the agent can only do the actions in `protocol.py`. Never add a "run command" action to a LAN service with this level of security.

## Packaging and gotchas

**Packaging.** `pyinstaller build/couch-remote.spec` produces one `CouchRemote.exe` with `--noconsole`, with `web/dist` bundled as data and read through `sys._MEIPASS`. To start it at login, put a shortcut in `shell:startup`. No installer is needed for this version.

| Gotcha | What happens | Fix |
| --- | --- | --- |
| Windows Firewall | First run shows an "allow access" prompt; if dismissed, the phone can't connect | Add a rule for your phone's address only; see [README.md](README.md) |
| Network marked Public | The firewall blocks inbound connections even after allowing | Keep it Public and add that same rule |
| Laptop IP changes (DHCP) | The phone shortcut points at a dead address | Reserve the laptop's IP in the router, or rescan the QR |
| Laptop sleeps | The connection drops, and the phone can't wake it | Expected; the phone shows "Laptop offline" |
| Router client isolation | Phone and laptop can't see each other at all | Turn off AP or client isolation (common on guest networks) |
| No HTTPS | No service worker or full PWA install | Use the home-screen shortcut (v2 doc fixes this) |
| SmartScreen / antivirus | An unsigned PyInstaller .exe may be flagged | Click "Run anyway", or sign it later |

## Build phases

Each phase ends with something usable.

- [ ] **Phase 0: proof (an evening).** aiohttp server, one HTML page with 5 buttons, `SendInput` media keys, no auth.
- [ ] **Phase 1: real remote.** WebSocket protocol, React UI, pycaw volume slider, reconnect logic.
- [ ] **Phase 2: pairing.** Tray icon, QR code, pairing codes, device tokens, revoke.
- [ ] **Phase 3: now playing.** SMTC controller, live title and play state, seek where supported.
- [ ] **Phase 4: ship it to yourself.** PyInstaller .exe, startup shortcut, firewall check.
- [ ] **Phase 5: Linux.** MPRIS controller so it also works when you boot Arch from the external SSD.
