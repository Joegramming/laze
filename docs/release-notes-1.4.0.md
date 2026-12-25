Laze lets your phone control what's playing on your Windows laptop, over Wi-Fi. This
version has an installer, so you no longer need Python or a firewall command.

**Download `laze-1.4.0-setup.exe`** below. The zip is for people who want to run Laze
with their own Python.

## Start

1. Open the setup file, and leave **Start Laze** ticked.
2. Scan the QR code with your phone, and open the link.
3. Bookmark the page that opens.

<!-- UNTESTED: moving from the zip to the installer -->
The [user guide](https://github.com/Joegramming/laze/blob/main/docs/user-guide.md) has
every step, including
[moving from the zip](https://github.com/Joegramming/laze/blob/main/docs/user-guide.md#move-from-the-zip).

**Use Laze only on Wi-Fi you trust, because its traffic isn't encrypted.** The installer
lets every device on your Wi-Fi reach Laze, and
[pairing is the only lock](https://github.com/Joegramming/laze/blob/main/docs/user-guide.md#staying-safe).

## New

- An installer, with a Start menu entry and an uninstaller.
- Closing the pairing window cancels its QR code.
- One device can't use up all of Laze's connections and keep your phone out.
- Fixed: Laze could crash just after you quit it.

## Known issues

<!-- UNTESTED: what Windows shows for a downloaded setup file -->
- Laze isn't signed, so Windows may warn you, and Smart App Control may block it.
- It needs Windows 11, and has been tested with Android phones only.
- It doesn't start with Windows.
- With media in two tabs of one browser, it can control only one.

The matching source is **Source code (zip)** below.
