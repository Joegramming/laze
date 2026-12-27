# Laze

> **Just want to use Laze?** Download it from the
> [latest release](https://github.com/Joegramming/laze/releases/latest), and follow the
> [user guide](docs/user-guide.md). This page is for developers.

Laze lets your phone control the media on your Windows laptop, over Wi-Fi: play/pause,
skip, seek, volume, mute, and what's playing. It's made for watching in bed. The laptop
runs a tray icon and a small web server, and the phone opens a page, so there's no phone
app.

**Use Laze only on Wi-Fi you trust, because its traffic isn't encrypted.** See
[Security](#security).

<img src="docs/phone.png" width="270" alt="The Laze page on a phone: title, time bar, volume and skip buttons above a large moon that plays and pauses">

## How it works

1. `agent/`, in Python, runs on the laptop. It serves the page and a WebSocket on port
   8765, with aiohttp.
2. `web/`, in React, is the page. The build puts it in `web/dist`.
3. To pair, the laptop shows a QR code with a one-time code. The page swaps the code for a
   key, and keeps the key in the browser.
4. The page sends that key as its first WebSocket message. Only then does the laptop send
   what's playing or accept commands.
5. Commands go to the player that Windows lists, through its media controls. If Windows
   lists none, Laze presses the media key.

| File | What it does |
|---|---|
| `agent/main.py` | Starts and stops Laze, and limits connections |
| `agent/server.py` | The web server: page, pairing and WebSocket |
| `agent/protocol.py` | The fixed list of actions, and checks on every message |
| `agent/pairing.py` | Codes, keys and the list of paired phones |
| `agent/network.py` | Finds the Wi-Fi or Ethernet address, even with a VPN on |
| `agent/controllers/` | Windows' media controls and volume |
| `agent/tray.py` | The tray icon and its windows |
| `agent/update.py` | Looks for a newer version on GitHub |
| `laze.spec`, `installer.iss` | Build `Laze.exe` and the setup file |

The paired phones, the log and the laptop's last address (`last-address.txt`) are in
`%LOCALAPPDATA%\Laze`. [design-v1.md](design-v1.md) is the original plan, and
[docs/packaging-plan.md](docs/packaging-plan.md) explains the installer.

## Run from source

You need Windows 11, [Python](https://www.python.org/downloads/) 3.11 or newer (tested
with 3.14) and [Node.js](https://nodejs.org/) 22.12 or newer.

1. Add the [firewall rule](#firewall-rule), before the first start.
2. Clone the repository, and double-click `laze.cmd`, or run `./laze.cmd` in Git Bash. The
   first start needs internet and takes longer, while it installs the packages. Its window
   then closes, and a moon icon appears near the clock, or behind the **^** arrow.
3. Pair your phone as in the [user guide](docs/user-guide.md#pair-your-phone).

`laze.cmd --local` lets only the laptop itself connect, and needs no firewall rule. Only
one copy of Laze runs at a time, including an installed one.

<a id="set-up"></a>

## Run from the zip

The zip has the page already built, so it needs Python but not Node.js. Most people
should use the setup file instead.

1. Add the [firewall rule](#firewall-rule), before the first start.
2. Download the zip named after the version, like `laze-1.5.0.zip`, from the
   [latest release](https://github.com/Joegramming/laze/releases/latest). Don't use
   **Source code (zip)**: it needs Node.js.
3. Right-click the zip, choose **Extract All**, and pick a folder you'll keep. Don't skip
   this: Windows can show the zip as a normal folder, but Laze can't start from inside it.
4. Open the extracted folder, then the folder named after the version inside it, and
   double-click `laze.cmd`. If Python isn't found, install it again and let it add Python
   to PATH.

**To update,** quit Laze and extract the new zip the same way. Copy everything in the
folder named after the version into your old Laze folder, replacing the files. Your phones
stay paired.

**To uninstall,** quit Laze, remove the firewall rule, then delete the Laze folder and
`%LOCALAPPDATA%\Laze`.

## Firewall rule

The installer adds its own rule. From source or the zip, you add one for Python. Do this
before the first start: if you cancel Windows' own prompt instead, it can add a block
rule that overrides this one.

Find your phone's IP address in its Wi-Fi settings. It looks like `10.0.0.7`.
Then open PowerShell and find your Python:

```powershell
python -c "import sys; print(sys._base_executable)"
```

Now open PowerShell as administrator (right-click it in the Start menu). Run
this command with your own values in place of `PHONE_IP` and `PYTHON_PATH`:

```powershell
New-NetFirewallRule -DisplayName "Laze (phone only)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -RemoteAddress PHONE_IP -Program "PYTHON_PATH"
```

This lets only your phone reach Laze, on port 8765. For more phones, separate their
addresses with commas. You don't need to change your Wi-Fi from Public to Private. To
remove the rule:

```powershell
Remove-NetFirewallRule -DisplayName "Laze (phone only)"
```

<a id="if-it-doesnt-work"></a>

**If your phone gets a new IP address,** update the rule with every phone's address, in
PowerShell as administrator. Reserving the phone's and laptop's addresses in your router
stops them from changing.

```powershell
Set-NetFirewallRule -DisplayName "Laze (phone only)" -RemoteAddress NEW_PHONE_IP
```

**If Windows blocks Python,** this lists any block rules for it, in PowerShell as
administrator:

```powershell
Get-NetFirewallApplicationFilter -Program "PYTHON_PATH" | Get-NetFirewallRule | Where-Object Action -eq Block
```

If it lists any, delete them under Inbound Rules in **Windows Defender Firewall with
Advanced Security**.

For VPNs and other problems, see the [user guide](docs/user-guide.md#fix-a-problem).

## Test

Start Laze from source once first, so its packages are installed.

```powershell
.venv\Scripts\python -m pytest
npm --prefix web test
npm --prefix web run check
```

## Build the release files

Install Inno Setup 7 (`winget install JRSoftware.InnoSetup.7`), commit your changes, then
run:

```powershell
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\python scripts\build_release.py
```

This builds the setup file and the zip in `dist`, from the last commit, and prints their
SHA-256 hashes. It stops if a bundled library has no license file.

## Security

**Use Laze only on Wi-Fi you trust.** Quit it before you join a network in a café, hotel
or airport.

- **Traffic is not encrypted.** Someone able to capture traffic on your Wi-Fi could see
  what's playing, copy a phone's key and control your media. Removing the phone from the
  moon's menu makes its key useless.
- **The installer lets any device on the same local network reach Laze.** Its rule allows
  only `C:\Program Files\Laze\Laze.exe`, on TCP port 8765, from the local subnet, on
  Public, Private and Domain networks. The manual rule above lets in only your phone's
  address.
- **Pairing is the only lock.** An unpaired device can open the page, but it can't control
  anything or see what's playing.
- **Codes** are long and random, work once, and expire after 2 minutes. A new code, or
  closing the window, cancels the old one.
- **Keys** are sent as the first message, never in an address. The laptop stores only their
  SHA-256 hashes. If the list of phones is damaged, every phone is refused.
- **Paired phones** can use only the fixed list of media actions in `agent/protocol.py`.
  Showing a pairing code and removing a phone happen only on the laptop, never over the
  network.
- **Connections** from other websites or public internet addresses are refused. One that
  sends no key within 5 seconds is closed, and each device can hold at most 20.
- **The installer** isn't signed. It needs admin rights, so that only admins can change the
  folder its firewall rule trusts. Laze itself doesn't run as admin.
- **Once running,** Laze contacts only GitHub, to check for a new version. GitHub sees your
  internet address, as with any website, but nothing about your phones or media. Laze never
  downloads or installs an update by itself.

## Known limits

- With media in two tabs of one browser, Laze can control only the one the browser shows to
  Windows.
- It doesn't start by itself when you sign in to Windows.
- It has been tested with Android phones only.
- The installed app has not yet been tested on a PC that never had Python.

## License

[GPL-3.0](LICENSE). The Familjen Grotesk font has its own
[Open Font License](web/src/fonts/OFL.txt).
