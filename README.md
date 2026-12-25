# Laze

Control the media on your Windows laptop from your phone, over Wi-Fi. Made for
watching in bed: play/pause, skip, seek, volume, mute, and what's playing.

There is no phone app to install. Laze runs as a tray icon on the laptop, and
your phone opens a web page that you pair once by scanning a QR code.

<img src="docs/phone.png" width="270" alt="The Laze page on a phone: title, time bar, volume and skip buttons above a large moon that plays and pauses">

## What you need

- Windows 11
- [Python](https://www.python.org/downloads/) 3.11 or newer (tested with 3.14).
  If its installer offers to add Python to PATH, say yes.
- A phone on the same Wi-Fi (tested on Android only). Guest networks often stop
  devices from reaching each other.

## Set up

**1. Let your phone through the Windows firewall.** Do this before the first
start. If you cancel Windows' own prompt instead, it can add a block rule that
overrides this one.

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

This lets only your phone reach Laze. For more phones, separate their addresses
with commas. You don't need to change your Wi-Fi from Public to Private. To
remove the rule:

```powershell
Remove-NetFirewallRule -DisplayName "Laze (phone only)"
```

**2. Start Laze.** Open the
[latest release](https://github.com/Joegramming/laze/releases/latest) and download
the zip named after the version, like `laze-1.3.0.zip`. Don't use **Source code
(zip)**: it needs extra tools. Extract the zip to a folder you'll keep, open the
folder named after the version inside it, and double-click `laze.cmd`. The first
start needs internet and takes longer while it installs its packages. Its window
then closes, and a moon icon appears near the clock, or behind the **^** arrow.

**3. Pair your phone.** Scan the QR code that opens. It works once, for 2 minutes.
When the buttons appear, bookmark the page or add it to your home screen.

## Everyday use

Double-click `laze.cmd` to start Laze, then open your bookmark. You don't need to
pair again.

Right-click the moon to pair or remove a phone, open the log, or quit.

## Updating

Laze asks GitHub for the latest version shortly after it starts, then once a day.
If there's a newer one, you get one notification, and the moon's menu gets a
**Get Laze** item that opens the download page. Laze never downloads or installs
it for you.

Quit Laze and download the new zip from the
[latest release](https://github.com/Joegramming/laze/releases/latest), as in step 2.
Extract it, open the folder named after the version, and copy everything there into
your old Laze folder, replacing the files. Then start `laze.cmd` again. Your phones stay
paired.

## If it doesn't work

- **The page doesn't open on your phone.** Check that the moon icon is there and
  both devices are on the same Wi-Fi. Then check for the problems below.
- **You use a VPN on the laptop.** Laze uses your Wi-Fi or Ethernet address even
  when a VPN is on, but some VPNs also block other devices on your network. If the
  page doesn't open, turn on the VPN's "allow local network" setting (its name
  varies), or turn the VPN off. If you changed the VPN while Laze was running,
  quit Laze and start it again.
- **The phone has a new IP address.** Update the rule with every phone's address,
  in PowerShell as administrator:

  ```powershell
  Set-NetFirewallRule -DisplayName "Laze (phone only)" -RemoteAddress NEW_PHONE_IP
  ```

- **Windows is blocking Python.** This lists any block rules for it, in
  PowerShell as administrator:

  ```powershell
  Get-NetFirewallApplicationFilter -Program "PYTHON_PATH" | Get-NetFirewallRule | Where-Object Action -eq Block
  ```

  If it lists any, delete them under Inbound Rules in **Windows Defender Firewall
  with Advanced Security**.
- **The laptop has a new IP address.** Quit Laze and start it again. Then choose
  **Pair a phone** and make a new bookmark.

Reserving both IP addresses in your router stops them from changing.

## Security

- Only paired phones can control the laptop, and only with a fixed list of
  media actions.
- Phones can be paired or removed only from the laptop itself.
- Once running, Laze contacts only GitHub, to check for a new version. GitHub sees
  your internet address, as with any website, but nothing about your phones or
  media.
- **Traffic is not encrypted.** Someone able to capture traffic on your Wi-Fi
  could see what's playing, copy your phone's key and control your media.
  Removing the phone from the moon's menu makes its key useless.

## Known limits

- With media in two tabs of one browser, Laze can control only the one the
  browser shows to Windows.
- It doesn't start by itself when you sign in to Windows.

## Uninstall

Quit Laze, remove the firewall rule, then delete the Laze folder and
`%LOCALAPPDATA%\Laze`, which holds the paired phones and the log.

## Development

Use a Git clone, not the release zip, and install [Node.js](https://nodejs.org/)
22.12 or newer. Start Laze once first, so its packages are installed.

```powershell
.venv\Scripts\python -m pytest
npm --prefix web test
npm --prefix web run check
```

`laze.cmd --local` lets only the laptop itself connect.

`.venv\Scripts\python scripts\build_release.py` builds the release zip in `dist`,
from the last commit.

## License

[GPL-3.0](LICENSE). The Familjen Grotesk font has its own
[Open Font License](web/src/fonts/OFL.txt).
