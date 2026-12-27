# Laze user guide

Laze lets your phone control what's playing on your Windows laptop: play, pause,
skip, volume and mute. You don't need an app on your phone.

> **Use Laze only on Wi-Fi you trust, because its traffic isn't encrypted.** Quit it
> before you use Wi-Fi in a café, hotel or airport. [Staying safe](#staying-safe)
> explains why.

<img src="phone.png" width="220" alt="The Laze page on a phone: title, time bar, volume and skip buttons above a large moon that plays and pauses">

- [Install](#install)
- [Pair your phone](#pair-your-phone)
- [Use it](#use-it)
- [Update](#update)
- [Move from the zip](#move-from-the-zip)
- [Fix a problem](#fix-a-problem)
- [Staying safe](#staying-safe)
- [Uninstall](#uninstall)

## Install

You need a laptop with Windows 11, and a phone on the same Wi-Fi. Laze has been tested
with Android phones only. Guest Wi-Fi often stops phones and laptops from reaching
each other.

Not yet tested on a PC that never had Python. If Laze doesn't start on yours, please
[tell us](https://github.com/Joegramming/laze/issues).

1. Open the [latest release](https://github.com/Joegramming/laze/releases/latest).
2. Download the file that ends in `setup.exe`, like `laze-1.4.0-setup.exe`.
3. Open it. If Windows warns you, see below.
4. Choose **Yes** when Windows asks for permission. Laze needs it to install itself and
   to let your phone reach it.
5. Leave **Start Laze** ticked, and finish.

A small moon appears near the clock. It may be hidden behind the **^** arrow.

### If Windows warns you

Windows will probably say **"Windows protected your PC"**. It shows this for
apps that don't carry a checked maker's name, and Laze doesn't have one yet.

If you downloaded Laze from the link above, choose **More info**, then **Run anyway**.
If you got it anywhere else, delete it.

Some PCs have a stricter check called **Smart App Control**. It may block Laze, with no
way to allow it. Don't turn it off for Laze.

## Pair your phone

1. When no phone is paired yet, Laze opens a window with a QR code.
2. Scan the code with your phone's camera, and open the link. The code works once, for
   2 minutes. If it runs out, choose **New QR**.
3. When the buttons appear, bookmark the page or add it to your home screen.

Your browser may show **"Not secure"** or a warning icon next to the address. That's
expected, because Laze's traffic isn't encrypted. [Staying safe](#staying-safe) explains
what that means.

To pair another phone, right-click the moon and choose **Pair a phone**.

## Use it

1. Open **Laze** from the Start menu. It doesn't start by itself with Windows.
2. Play something on the laptop.
3. Open your bookmark on the phone. You don't need to pair again.

The skip buttons move 5 seconds. To make them move 10, tap **Skip: 5s** at the top right of
the page. Tap it again to go back. Each phone remembers its own choice. If your laptop's
address changes and you pair again, the choice goes back to 5.

Right-click the moon to pair or remove a phone, open the log, or quit.

If two tabs in one browser are playing, Laze can control only one of them. Windows
decides which.

## Update

Laze tells you when there's a new version. It never downloads or installs one by
itself.

1. Right-click the moon and choose **Get Laze**. It opens the download page.
2. Download the new file that ends in `setup.exe`.
3. Right-click the moon and choose **Quit**.
4. Open the file you downloaded, and follow the steps.

Your phones stay paired.

## Move from the zip

Follow these steps if you used to start Laze with `laze.cmd`.

1. Right-click the moon and choose **Quit**.
2. Remove the old firewall rule, because the installer adds its own:
   1. Open the Start menu, type **Windows Defender Firewall with Advanced Security**,
      and open it.
   2. Choose **Inbound Rules** on the left.
   3. Right-click **Laze (phone only)**, and choose **Delete**.
3. [Install Laze](#install). Your phones stay paired.
4. Check that your phone works, then delete the old Laze folder.

The zip's rule let in only your phone. The installer lets in every device on your
Wi-Fi, so read [Staying safe](#staying-safe).

## Fix a problem

**The page says "Can't reach your laptop".** The phone has had no connection for about
10 seconds. Wake the laptop, check that the moon is near the clock, and check that both are
on the same Wi-Fi. The phone keeps trying, and the message goes away when it connects. If it
doesn't, choose **Pair a phone** on the laptop and scan again.

**The page doesn't open on your phone.** Check that the moon is near the clock, and that
your phone and laptop are on the same Wi-Fi, not a guest one. Then try the steps below.

**It worked before, and now the page doesn't open.** Your laptop's address on the Wi-Fi
may have changed. Laze looks for this when it starts.

1. If you were on another Wi-Fi and are now back on your usual one, try your old bookmark
   first. It may work again.
2. Quit Laze and start it again. If the address changed, Laze tells you once.
3. Choose **Pair a phone**, and scan the QR code.
4. When the buttons appear, make a new bookmark. The old one no longer works.

You don't need to remove your phone first. It gets a new number, and the old one stays in
**Remove a phone** until you remove it.

If the address changes while Laze is running, **Pair a phone** tells you to quit Laze and
start it again. Do that only on Wi-Fi you trust.

To stop this from happening again, look for "reserve address" in your router's settings.

**You use a VPN on the laptop.** Some VPNs block other devices on your Wi-Fi. Turn on the
VPN's "allow local network" setting, or turn the VPN off. Then quit Laze and start it
again.

**The firewall may be blocking Laze.**

1. Quit Laze, and run the setup file again. It puts Laze's firewall rule back.
2. Open **Windows Security**, then **Firewall & network protection**. Choose the network
   marked **active**.
3. Check that **"Blocks all incoming connections"** is off. It overrides Laze's rule.

You don't need to turn the firewall off, or change your Wi-Fi from Public to Private.

**Something else is wrong.** [Tell us on GitHub](https://github.com/Joegramming/laze/issues).
**Open logs** in the moon's menu shows what went wrong. Read it before you share any of
it, because everyone can see what you post.

## Staying safe

- **Use Laze only on Wi-Fi you trust.** Quit it before you join a network in a café,
  hotel or airport.
- **Laze's traffic isn't encrypted.** Someone who can listen in on your Wi-Fi could see
  what's playing, copy your phone's key and control your media.
- **Every device on the same Wi-Fi can reach Laze**, not only your phone. This is true
  whether Windows calls the network Public or Private.
- **Pairing is the only lock.** A device that isn't paired can open the page, but it
  can't control anything or see what's playing. A paired phone can only use the media
  buttons.
- **Don't share a QR code or its link.** Whoever uses it first is paired.
- **Lost your phone, or worried about it?** Right-click the moon, choose **Remove a
  phone**, and that phone stops working at once.
- Phones can be paired or removed only on the laptop.
- Laze contacts only GitHub, to look for a new version. GitHub sees your internet
  address, as any website does, but nothing about your phones or what you play.

## Uninstall

1. Right-click the moon and choose **Quit**.
2. Open **Settings**, then **Apps**, then **Installed apps**.
3. Find **Laze**, choose the **three dots**, then **Uninstall**.
4. Choose **Yes** when it asks if you want to remove Laze.
5. It then asks if you also want to delete your paired phones and Laze's log. Choose
   **No** if you may install Laze again, and your phones will stay paired.

This also removes Laze's firewall rule.
