Laze is easier to install: you no longer need Node.js.

**To install:** download **laze-1.3.0.zip** below, not "Source code (zip)". Then
follow the [setup steps](https://github.com/Joegramming/laze#set-up). You need
Windows 11 and Python 3.11 or newer. Tested with Android phones only.

**To update from 1.2.1:** quit Laze, extract the zip, and copy everything in its
`laze-1.3.0` folder over your old Laze folder. Your phones stay paired.

## New

- The download has the phone page ready inside, so Laze starts without Node.js.
- When a newer version is out, Laze shows one notification and a **Get Laze** item
  in the moon's menu. It never downloads or installs anything by itself. To do
  this, Laze contacts GitHub shortly after it starts and then once a day.

## Fixed

- With a VPN on, the QR code could lead to an address your phone can't reach. Laze
  now uses your Wi-Fi or Ethernet address. Some VPNs also block other devices on
  your network; see
  [If it doesn't work](https://github.com/Joegramming/laze#if-it-doesnt-work).

## Good to know

Traffic between the phone and the laptop is not encrypted. See
[Security](https://github.com/Joegramming/laze#security).
