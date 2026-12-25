# Packaging plan: Laze as an .exe

Written for 1.3.0, updated for 1.4.0. On Dec 26, 2026, installing, pairing,
updating and uninstalling worked on the build laptop. Text marked `<!-- UNTESTED -->` in
the user guide and the 1.4.0 release notes still needs checking; remove each mark once
it's confirmed.

## Decision

Build a one-folder app with **PyInstaller** (`laze.spec`), and wrap it in an **Inno
Setup** installer (`installer.iss`). It's unsigned for now.

This removes the Python requirement and the manual firewall rule. The first plan was
to install for one user, without admin rights. The installer needs admin instead: it
adds the firewall rule, and that rule trusts whatever is at the program's path, so
only admins may change that folder.

## Options

| Option | Good | Bad |
|---|---|---|
| Release zip (1.3.0) | Simple, and people can read what they run | Needs Python and a slow first start |
| **PyInstaller, one folder** | Prototype works with no change to Laze's code. Starts in 1 to 6 seconds | 50 MB on disk, 25 MB zipped |
| PyInstaller, one file | A single file to download | Unpacks itself to a temporary folder at every start. Leftovers stay if it crashes |
| Python's embeddable package | Official Python, and little to build | We would write our own launcher. It has no pip, and Laze's windows need Tk, which would have to be added (not tested) |
| Nuitka | Real compiled program | Needs a C compiler and long builds, for no gain Laze needs (from general knowledge, not tested) |
| MSIX or Microsoft Store | No download warning from the Store, automatic updates | Store account and review. Whether Laze's tray and firewall setup fit is not checked |

## What the 1.3.0 prototype showed

`pyinstaller --noconfirm laze.spec` makes `dist/Laze/Laze.exe`. Tested with
`--local`, a temporary data folder, and Python and Node.js off the PATH:

- The page opened after 1 second in one build, and after 6 in another. Both were
  first starts; the cause of the difference isn't known.
- A paired phone got the live state. An unpaired one was refused.
- It kept running past its first update check, with a clean log.

Not tested: a phone over Wi-Fi, a PC that never had Python, antivirus programs,
the message boxes, and an installer.

## Firewall

The installer first deletes every inbound rule for `C:\Program Files\Laze\Laze.exe`,
including any block rule Windows added, because a block beats an allow. Then it adds
one rule: that program only, TCP port 8765, from the local subnet, on every network
type (`profile=any`: Private, Public and Domain).

- The zip's rule lets in only the phone's address. The installer's lets in any device
  on the same local network, so pairing is the only lock.
- The folder is always the same, so the rule still fits after an update.
- People who move from the zip should remove the old rule, which names `python.exe`.

## Warnings for unsigned apps

SmartScreen, the Windows check on downloaded programs, shows "Windows protected
your PC" for an unsigned app. People must choose **Run anyway**. Each new unsigned
version starts again with no reputation.

Signing shows the publisher's name, but new signed apps can still get a warning
until they build a reputation. [Microsoft says](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation)
expensive EV certificates no longer skip it.

- [SignPath Foundation](https://signpath.org/) signs open source projects for free.
  It checks that the file was built from the public code, so the build would have
  to move to an automated service such as GitHub Actions. Its conditions still
  need checking.
- Microsoft's Artifact Signing starts at $9.99 a month. Who may join needs checking.

Smart App Control, a stricter check on some Windows 11 PCs, can block unsigned apps,
and [Microsoft offers no way to allow just one](https://support.microsoft.com/en-us/topic/what-is-smart-app-control-285ea03d-fa88-4d56-882e-6698afdb7003).

Until then, the user guide says the warning is expected, and the release should list the
file's SHA-256 checksum. Never tell people to turn SmartScreen or Smart App Control
off.

## Updates

Keep today's notice. The new installer replaces the old files in the same folder,
and asks people to quit Laze first if it's running. Paired phones stay in `%LOCALAPPDATA%\Laze`.
Don't add automatic installs before releases are signed: a stolen GitHub account
could then reach every user.

## Uninstalling

The installer adds Laze to **Installed apps**. Its uninstaller removes the program
folder and the firewall rule, then asks before deleting `%LOCALAPPDATA%\Laze`, which
holds the phones and the log. No is the default.

## License duties

Not legal advice. Laze is GPL-3.0, and an .exe is what the license calls "object
code". Section 6(d) of [LICENSE](../LICENSE) allows offering it as a download if
the matching source is offered in the same way. So:

- Publish each .exe on the same GitHub release as its source, and say so there.
  Include the build script, and keep the source up as long as the .exe.
- Ship `LICENSE`, the font's `OFL.txt`, and the license texts of Python and every
  bundled library. `scripts/licenses.py` collects them, and the build stops if one is
  missing.
- pystray is LGPL-3.0, which works with GPL-3.0. Its license text and source must
  be available too.
- [PyInstaller's license](https://pyinstaller.org/en/stable/license.html) allows
  shipping the apps it builds under any license that fits their libraries.

## Next steps

1. Test moving from the zip, and the warning on a downloaded setup file.
2. Try it on a PC that never had Python.
3. Later: build it on GitHub Actions, then apply to SignPath.
