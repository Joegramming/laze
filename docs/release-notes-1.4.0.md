Laze lets your phone control what's playing on your Windows laptop, over Wi-Fi.

**Download `laze-1.4.0-setup.exe`** below. For Windows 11. Your phone and laptop must be on the same Wi-Fi. (The zip is for people who want to run Laze with their own Python.)

## Start

1. Open the setup file. If "Windows protected your PC" appears, choose **More info**, then **Run anyway**. Then choose **Yes** when Windows asks for permission.
2. Leave **Start Laze** ticked, and finish.
3. Scan the QR code with your phone, and open the link.
4. Bookmark the page that opens.

**Use Laze only on Wi-Fi you trust, because its traffic isn't encrypted.** The installer lets every device on your Wi-Fi reach Laze, and [pairing is the only lock](https://github.com/Joegramming/laze/blob/main/docs/user-guide.md#staying-safe).

The [user guide](https://github.com/Joegramming/laze/blob/main/docs/user-guide.md) has every step, including [moving from the zip](https://github.com/Joegramming/laze/blob/main/docs/user-guide.md#move-from-the-zip).

## New

- An installer: you no longer need Python or a firewall command. It adds Laze to the Start menu, and you can uninstall it like any app.
- Closing the pairing window cancels its QR code.
- One device can't use up all of Laze's connections and keep your phone out.
- Fixed: Laze could crash just after you quit it.
- Zip only: `laze.cmd` now tells you if you forgot to extract the zip first.

## Known issues

- Laze isn't signed, so Windows may warn you. Smart App Control, on some PCs, may block it with no way to allow it.
- It has been tested with Android phones only.
- Not yet tested on a PC that never had Python.
- It doesn't start with Windows.
- With media in two tabs of one browser, it can control only one.

The matching source is **Source code (zip)** below.
