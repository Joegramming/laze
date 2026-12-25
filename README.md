# Laze

Control the media on your Windows laptop from your phone, over Wi-Fi. Made for
watching in bed: play/pause, skip, seek, volume, mute, and what's playing.

There is no phone app to install. Laze runs as a tray icon on the laptop, and
your phone opens a web page that you pair once by scanning a QR code.

<img src="docs/phone.png" width="270" alt="The Laze page on a phone: title, time bar, volume and skip buttons above a large moon that plays and pauses">

## What you need

- Windows 11
- A phone on the same Wi-Fi (tested on Android only). Guest networks often stop
  devices from reaching each other.

## Set up

<!-- UNTESTED: everything in this section, with the installed app -->

**1. Install Laze.** Open the
[latest release](https://github.com/Joegramming/laze/releases/latest) and download
the setup file named after the version, like `laze-1.4.0-setup.exe`. Run it and
accept the admin prompt. It needs admin rights to install to `C:\Program Files\Laze`
and to let your phone through the Windows firewall. Read [Security](#security)
first: that firewall rule lets in more than your phone.

<!-- UNTESTED: what Windows shows for a downloaded setup file -->
Laze isn't signed, so Windows may show "Windows protected your PC". If you
downloaded it from the link above, choose **More info**, then **Run anyway**. If
Smart App Control is on, it may block Laze with no way to allow it. Don't turn it
off for Laze.

**2. Start Laze.** Leave **Start Laze** ticked at the end of the setup, or open
Laze from the Start menu. A moon icon appears near the clock, or behind the **^**
arrow.

**3. Pair your phone.** Scan the QR code that opens. It works once, for 2 minutes.
When the buttons appear, bookmark the page or add it to your home screen.

You can also [use the zip](#use-the-zip-instead), which lets in only your phone's
address but needs Python and more steps.

## Everyday use

Open Laze from the Start menu, then open your bookmark. You don't need to
pair again.

Right-click the moon to pair or remove a phone, open the log, or quit.

## Updating

Laze asks GitHub for the latest version shortly after it starts, then once a day.
If there's a newer one, you get one notification, and the moon's menu gets a
**Get Laze** item that opens the download page. Laze never downloads or installs
it for you.

<!-- UNTESTED: updating over an older installed version -->
Quit Laze, then download and run the new setup file. Your phones stay paired.

<!-- UNTESTED: moving from the zip to the installer -->
**Moving from the zip:** quit Laze, remove the zip's
[firewall rule](#use-the-zip-instead) and run the setup file. Your phones stay
paired. Then delete the old Laze folder.

## If it doesn't work

- **The page doesn't open on your phone.** Check that the moon icon is there and
  both devices are on the same Wi-Fi. Then check for the problems below.
- **You use a VPN on the laptop.** Laze uses your Wi-Fi or Ethernet address even
  when a VPN is on, but some VPNs also block other devices on your network. If the
  page doesn't open, turn on the VPN's "allow local network" setting (its name
  varies), or turn the VPN off. If you changed the VPN while Laze was running,
  quit Laze and start it again.
<!-- UNTESTED: running the setup again to repair the rule -->
- **The firewall is blocking Laze.** Quit Laze and run the setup file again. It
  removes every incoming rule for the installed Laze, then adds its own. In
  **Windows Security > Firewall & network protection**, also check that "Blocks all
  incoming connections" is off for your network: it overrides Laze's rule.
- **The laptop has a new IP address.** Quit Laze and start it again. Then choose
  **Pair a phone** and make a new bookmark.

Reserving the laptop's IP address in your router stops it from changing.

## Security

**Use Laze only on Wi-Fi you trust.** Quit it before you join a network in a café,
hotel or airport.

<!-- UNTESTED: the installed rule on Wi-Fi marked Public -->
- **The installer lets any device on the same local network reach Laze**, not only
  your phone. This is true whether Windows calls the network Public or Private.
- **Pairing is the only lock.** An unpaired device can open the page, but it can't
  control anything or see what's playing. Paired phones can use only a fixed list
  of media actions.
- **Traffic is not encrypted.** Someone able to capture traffic on your Wi-Fi
  could see what's playing, copy your phone's key and control your media.
  Removing the phone from the moon's menu makes its key useless.
- Phones can be paired or removed only from the laptop itself.
- Once running, Laze contacts only GitHub, to check for a new version. GitHub sees
  your internet address, as with any website, but nothing about your phones or
  media.

## Known limits

- With media in two tabs of one browser, Laze can control only the one the
  browser shows to Windows.
- It doesn't start by itself when you sign in to Windows.

## Uninstall

<!-- UNTESTED: uninstalling, and both answers to its question -->
Quit Laze, then uninstall it in **Settings > Apps > Installed apps**. This also
removes its firewall rule. It asks whether to delete your paired phones and the log,
which are in `%LOCALAPPDATA%\Laze`.

## Use the zip instead

The zip runs from its own folder, and you make the firewall rule yourself. You need
[Python](https://www.python.org/downloads/) 3.11 or newer (tested with 3.14). If its
installer offers to add Python to PATH, say yes.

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
the zip named after the version, like `laze-1.4.0.zip`. Don't use **Source code
(zip)**: it needs extra tools. Extract the zip to a folder you'll keep, open the
folder named after the version inside it, and double-click `laze.cmd`. The first
start needs internet and takes longer while it installs its packages. Its window
then closes, and the moon appears. Pair your phone as in [Set up](#set-up).

**To update:** quit Laze and extract the new zip. Open the folder named after the
version, and copy everything there into your old Laze folder, replacing the files.
Your phones stay paired.

**If your phone gets a new IP address,** update the rule with every phone's address,
in PowerShell as administrator:

```powershell
Set-NetFirewallRule -DisplayName "Laze (phone only)" -RemoteAddress NEW_PHONE_IP
```

**If Windows blocks Python,** this lists any block rules for it, in PowerShell as
administrator:

```powershell
Get-NetFirewallApplicationFilter -Program "PYTHON_PATH" | Get-NetFirewallRule | Where-Object Action -eq Block
```

If it lists any, delete them under Inbound Rules in **Windows Defender Firewall
with Advanced Security**.

**To uninstall:** quit Laze, remove the firewall rule, then delete the Laze folder
and `%LOCALAPPDATA%\Laze`.

## Development

Use a Git clone, not the release zip, and install [Node.js](https://nodejs.org/)
22.12 or newer. Start Laze once first, so its packages are installed.

```powershell
.venv\Scripts\python -m pytest
npm --prefix web test
npm --prefix web run check
```

`laze.cmd --local` lets only the laptop itself connect.

To build the setup file and the zip in `dist`, from the last commit, install Inno
Setup 7 (`winget install JRSoftware.InnoSetup.7`), then run:

```powershell
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\python scripts\build_release.py
```

## License

[GPL-3.0](LICENSE). The Familjen Grotesk font has its own
[Open Font License](web/src/fonts/OFL.txt).
