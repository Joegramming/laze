Laze lets your phone control what's playing on your Windows laptop, over Wi-Fi.

**Download `laze-1.5.0-setup.exe`** below. For Windows 11. Your phone and laptop must be on the same Wi-Fi. (The zip is for people who want to run Laze with their own Python.)

**Updating?** Quit Laze from the moon icon, then open the setup file. Your phones stay paired. If the Laze page is already open on your phone, reload it to get the new skip switch.

**New here?** The [user guide](https://github.com/Joegramming/laze/blob/main/docs/user-guide.md) has every step.

**Use Laze only on Wi-Fi you trust, because its traffic isn't encrypted.** The installer lets every device on your Wi-Fi reach Laze, and [pairing is the only lock](https://github.com/Joegramming/laze/blob/main/docs/user-guide.md#staying-safe).

## New

- **Skip 5 or 10 seconds.** Tap **Skip: 5s** at the top right of the phone page to switch. Each phone remembers its choice. It goes back to 5 if your laptop's address changes.
- **A warning when your laptop's address changes.** Your phone's bookmark stops working when that happens, so Laze now tells you when it starts and helps you pair again. It can't warn you the first time you run 1.5.0, because it has no earlier address to compare.
- **Pair a phone** no longer shows a QR code that can't work. If your laptop changed address or lost its network, it tells you what to do.
- **Clearer connection messages.** The phone page says "Connecting…" when it first opens. After about 10 seconds without a connection, it tells you what to check.

## Known issues

- Laze isn't signed, so Windows may warn you. Smart App Control, on some PCs, may block it with no way to allow it.
- It has been tested with Android phones only.
- Not yet tested on a PC that never had Python.
- It doesn't start with Windows.
- With media in two tabs of one browser, it can control only one.

The matching source is **Source code (zip)** below.
