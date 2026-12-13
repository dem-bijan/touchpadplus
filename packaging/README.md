# System pieces

This is the Linux side. The Windows installer is in [windows/](windows/): `touchpadplus.spec` (PyInstaller), `touchpadplus.iss`
(Inno Setup) and `build.ps1`, which runs both.

`install.sh` does all of this. This is what each piece is, for doing it by hand or fixing it.

## Touchpad access (`setup-system.sh`, needs root)

    sudo bash packaging/setup-system.sh            set up
    sudo bash packaging/setup-system.sh --remove   undo

- `70-touchpadplus.rules` tags touchpads and `/dev/uinput` with `uaccess`, so whoever is logged in at the machine can use
  them. No group membership, no reboot. It is numbered 70 so it runs before systemd's `73-seat-late.rules`, which turns
  the tag into an access entry.
- `/etc/modules-load.d/touchpadplus.conf` loads the `uinput` module at boot.

## Pointer lock

While you slide on a locked edge the touch is not forwarded to the system, so the cursor does not move and nothing is
clicked. The daemon grabs the real touchpad and re-emits everything else through a virtual one
("TouchPad+ virtual touchpad"). If the daemon stops, the grab is released and the real touchpad works again. Without
`/dev/uinput` access it logs a warning and runs without the lock; `--no-lock` turns it off on purpose.
If the pointer ever misbehaves: `systemctl --user stop touchpadplus` (the keyboard works regardless).

## Background service

`touchpadplus setup service` writes `~/.config/systemd/user/touchpadplus.service` for the Python that is running it and
starts it. The settings window's "Run in the background" switch uses the same code.

## Glass window (GNOME Shell extension)

The settings window is transparent. A transparent window only reads well when what is behind it is blurred, and GNOME gives
apps no way to ask for that, so `gnome-extension/touchpadplus-glass@touchpadplus` does the blurring for the TouchPad+
window only.

- `touchpadplus setup extension` installs and enables it (`--remove` undoes it). The settings window's Install button does
  the same.
- GNOME loads new extensions at login, so log out and back in once.
- The Transparency and Blur sliders then work live; the blur strength is read from `~/.config/touchpadplus/gui.toml`.
- Without the extension the window is solid. Nothing else depends on it.
- It declares the GNOME Shell versions it was tested on in `metadata.json`; elsewhere it is not installed.
