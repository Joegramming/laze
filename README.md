# Laze

Control the media on your Windows laptop from your phone, over Wi-Fi. Made for
watching in bed: play/pause, skip, seek, volume, mute, and what's playing.

There is no phone app to install. Laze runs as a tray icon on the laptop, and
your phone opens a web page that you pair once by scanning a QR code.

## What you need

- Windows 11
- [Python](https://www.python.org/downloads/) 3.11 or newer (tested with 3.14)
- [Node.js](https://nodejs.org/) 22.12 or newer
- A phone on the same Wi-Fi

## Set up

**1. Let your phone through the Windows firewall.** Do this before the first
start. If you cancel Windows' own prompt instead, it can add a block rule that
overrides this one.

Find your phone's IP address in its Wi-Fi settings. Then find your Python:

```powershell
python -c "import sys; print(sys._base_executable)"
```

Open PowerShell as administrator, and put both into this command:

```powershell
New-NetFirewallRule -DisplayName "Laze (phone only)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -RemoteAddress PHONE_IP -Program "PYTHON_PATH"
```

This lets only your phone reach Laze. You don't need to change your Wi-Fi from
Public to Private. To remove the rule:

```powershell
Remove-NetFirewallRule -DisplayName "Laze (phone only)"
```

**2. Start Laze.** Download this repository and double-click `laze.cmd`. The
first start takes longer while it installs its packages. Its window then
closes, and a moon icon appears near the clock, or behind the **^** arrow.

**3. Pair your phone.** Scan the QR code that opens. It works once, for 2 minutes.

Right-click the moon to pair or remove a phone, open the log, or quit.

If the phone or the laptop gets a new IP address, Laze stops working until you
update the firewall rule or pair again. Reserving both addresses in your router
prevents that.

## Security

- Only paired phones can control the laptop, and only with a fixed list of
  media actions.
- Phones can be paired or removed only from the laptop itself.
- **Traffic is not encrypted.** Someone able to capture traffic on your Wi-Fi
  could see what's playing, copy your phone's key and control your media.

## Known limits

- With media in two tabs of one browser, Laze can control only the one the
  browser shows to Windows.
- It doesn't start by itself when you sign in to Windows.

## Development

```powershell
.venv\Scripts\python -m pytest
npm --prefix web test
npm --prefix web run check
```

`laze.cmd --local` lets only the laptop itself connect.

## License

[GPL-3.0](LICENSE). The Familjen Grotesk font has its own
[Open Font License](web/src/fonts/OFL.txt).
