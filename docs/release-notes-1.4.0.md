Laze now has an installer: you no longer need Python or a firewall command.

**To install:** download **laze-1.4.0-setup.exe** below, then follow the
[setup steps](https://github.com/Joegramming/laze#set-up). You need Windows 11.
Tested with Android phones only.

<!-- UNTESTED: moving from the zip to the installer -->
**To move from the zip:** quit Laze, remove its firewall rule in PowerShell as
administrator, then run the setup file. Your phones stay paired.

```powershell
Remove-NetFirewallRule -DisplayName "Laze (phone only)"
```

Prefer the zip? **laze-1.4.0.zip** still works as before, and needs Python.

## New

- The installer adds Laze to the Start menu, sets its firewall rule, and removes both
  when you uninstall. It asks before deleting your paired phones.
- Closing the pairing window cancels its QR code.
- Each device can hold at most 20 connections open, so a stranger's can't keep your
  phone out.

## Fixed

- Laze could crash just after you quit it. Nothing was lost.

## Good to know

- **The installer lets any device on the same local network reach Laze.** Pairing is
  the only lock, and traffic is not encrypted, so use it only on Wi-Fi you trust. The
  zip can let in only your phone's address. See
  [Security](https://github.com/Joegramming/laze#security).
<!-- UNTESTED: what Windows shows for a downloaded setup file -->
- Laze isn't signed, so Windows may show "Windows protected your PC". Smart App
  Control may block it.

The source for these files is **Source code (zip)** below.
