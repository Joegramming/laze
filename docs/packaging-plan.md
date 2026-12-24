# Packaging plan: Laze as an .exe

Written for 1.3.0. Nothing here ships yet. A working prototype is on the
`packaging-prototype` branch, which is not on GitHub yet.

## Recommendation

Build a one-folder app with **PyInstaller**, and wrap it in an **Inno Setup**
installer that installs for one user, without admin rights. Start unsigned, and
apply for free signing from SignPath.

This removes the Python requirement. It does **not** remove the hardest step for
new users: the firewall rule still needs admin rights once.

## Options

| Option | Good | Bad |
|---|---|---|
| Release zip (1.3.0) | Simple, and people can read what they run | Needs Python and a slow first start |
| **PyInstaller, one folder** | Prototype works with no change to Laze's code. Starts in 1 to 6 seconds | 50 MB on disk, 25 MB zipped |
| PyInstaller, one file | A single file to download | Unpacks itself to a temporary folder at every start. Leftovers stay if it crashes |
| Python's embeddable package | Official Python, and little to build | We would write our own launcher. It has no pip, and Laze's windows need Tk, which would have to be added (not tested) |
| Nuitka | Real compiled program | Needs a C compiler and long builds, for no gain Laze needs (from general knowledge, not tested) |
| MSIX or Microsoft Store | No download warning from the Store, automatic updates | Store account and review. Whether Laze's tray and firewall setup fit is not checked |

## What the prototype showed

`pyinstaller --noconfirm laze.spec` makes `dist/Laze/Laze.exe`. Tested with
`--local`, a temporary data folder, and Python and Node.js off the PATH:

- The page opened after 1 second in one build, and after 6 in another. Both were
  first starts; the cause of the difference isn't known.
- A paired phone got the live state. An unpaired one was refused.
- It kept running past its first update check, with a clean log.

Not tested: a phone over Wi-Fi, a PC that never had Python, antivirus programs,
the message boxes, and an installer. Inno Setup isn't on the build laptop.

## Firewall

The rule names one program by its full path. Today that is `python.exe`, so
`Laze.exe` would be blocked until it has its own rule:

```powershell
New-NetFirewallRule -DisplayName "Laze (phone only)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -RemoteAddress PHONE_IP -Program "$env:LOCALAPPDATA\Programs\Laze\Laze.exe"
```

- Install to the same folder every time, so the rule survives updates.
- People who move from the zip should remove the old rule. The new one is safer:
  it allows only Laze, not every Python program on that port.
- The rule needs admin rights once, even though the installer doesn't. If someone
  cancels Windows' own prompt, Windows can add a block rule, and a block beats an
  allow. So the rule must come before the first start.
- Later, Laze could offer a button that shows the exact rule and asks for admin
  rights. That needs its own design and security review.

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

Until then, the README should say the warning is expected, and the release should
list the file's SHA-256 checksum. Never tell people to turn SmartScreen off.

## Updates

Keep today's notice. The new installer replaces the old files in the same folder,
after asking people to quit Laze. Paired phones stay in `%LOCALAPPDATA%\Laze`.
Don't add automatic installs before releases are signed: a stolen GitHub account
could then reach every user.

## Uninstalling

The installer adds Laze to **Installed apps**. Its uninstaller should:

- remove the program folder;
- ask before removing `%LOCALAPPDATA%\Laze`, which holds the phones and the log;
- show the command that removes the firewall rule, which needs admin rights.

The program must go in `%LOCALAPPDATA%\Programs\Laze`, never in
`%LOCALAPPDATA%\Laze`, or uninstalling could delete the paired phones.

## License duties

Not legal advice. Laze is GPL-3.0, and an .exe is what the license calls "object
code". Section 6(d) of [LICENSE](../LICENSE) allows offering it as a download if
the matching source is offered in the same way. So:

- Publish each .exe on the same GitHub release as its source, and say so there.
  Include the build script, and keep the source up as long as the .exe.
- Ship `LICENSE`, the font's `OFL.txt`, and the license texts of Python and every
  bundled library. The prototype has only the first two, so this must be done
  before any release.
- pystray is LGPL-3.0, which works with GPL-3.0. Its license text and source must
  be available too.
- [PyInstaller's license](https://pyinstaller.org/en/stable/license.html) allows
  shipping the apps it builds under any license that fits their libraries.

## Next steps

1. Try `Laze.exe` with a phone, and on a PC without Python.
2. Collect the library licenses during the build.
3. Write the Inno Setup script with
   [`PrivilegesRequired=lowest`](https://jrsoftware.org/ishelp/topic_setup_privilegesrequired.htm),
   which never asks for admin rights.
4. Build it on GitHub Actions, then apply to SignPath.
