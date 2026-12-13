# TouchPad+

Slide a finger along the edge of your touchpad to control your computer. For Linux and Windows 11.

- **Right edge:** volume
- **Left edge:** brightness
- **Bottom edge:** seek forward and back in whatever is playing (a video in the browser, Spotify, VLC; only a player that is actually playing)

While you slide, the pointer stays still and nothing gets clicked. A settings window lets you choose what each edge does,
how sensitive it is and how wide the edge is. Changes apply as you make them.

TouchPad+ is free software under the [MIT license](LICENSE). It runs entirely on your machine: no network access, no
accounts, no telemetry.

## Install on Linux

Open a terminal and run:

```
curl -fsSL https://github.com/dem-bijan/touchpadplus/releases/latest/download/touchpadplus-installer.sh | bash
```

That downloads one plain-text file and runs it. It installs what is missing (it asks for your password), sets up touchpad
access, adds TouchPad+ to your app menu, starts it at every login, and then checks each feature and tells you what works.
Open **TouchPad+** from your app menu to change the settings. Running the command again updates.

**Want to read it before running it?** You should be able to. Download first, unpack without installing, then decide:

```
curl -fsSLO https://github.com/dem-bijan/touchpadplus/releases/latest/download/touchpadplus-installer.sh
bash touchpadplus-installer.sh --extract touchpadplus-src     # unpacks the code, changes nothing else
bash touchpadplus-installer.sh                                # install
```

**Or install from the source** (the same installer, from a copy of this repository):

```
git clone https://github.com/dem-bijan/touchpadplus
cd touchpadplus
bash install.sh
```

### Requirements

- Linux with systemd (every mainstream distribution), and a multi-touch touchpad.
- Python 3.9 or newer.
- For the settings window: GTK 4.6 and libadwaita 1.1 or newer. Every current release of Ubuntu, Debian, Fedora, Arch and
  openSUSE has them, back to Ubuntu 22.04 and Debian 12. On an older system the gestures still work and you edit
  `~/.config/touchpadplus/config.toml` instead; the installer says so.
- The installer finds the rest itself and installs it with your package manager (apt, dnf, pacman or zypper).

### Something not working?

```
touchpadplus doctor
```

checks the touchpad, pointer lock, volume, brightness, media, the settings window and the background service, and says what
to do about anything that is not ready. Logs: `journalctl --user -u touchpadplus`. If the pointer ever misbehaves,
`systemctl --user stop touchpadplus` gives you the normal touchpad back at once.

### Update and remove

Run the install command again to update. To remove TouchPad+:

```
touchpadplus-uninstall
```

Your settings stay in `~/.config/touchpadplus` unless you add `--purge`.

## What the Linux installer changes

In your home folder: the app in `~/.local/share/touchpadplus`, commands in `~/.local/bin`, an app menu entry and icon, a
background service (`~/.config/systemd/user/touchpadplus.service`) and your settings in `~/.config/touchpadplus`.

With your password, only if needed:

- Missing packages (Python's GTK bindings, libadwaita, `gdbus`, a volume tool).
- A udev rule (`/etc/udev/rules.d/70-touchpadplus.rules`) and a module list (`/etc/modules-load.d/touchpadplus.conf`).
  Together they let whoever is logged in at the machine read the touchpad and create a virtual input device
  (`/dev/uinput`), which pointer lock needs. The catch: any program you run can then also create keyboard and mouse
  input, as with other input tools. Uninstalling removes both files.

On GNOME 46 to 51 it also offers a small Shell extension. It blurs the desktop behind the TouchPad+ window, which is what
makes the window look like glass, and it touches no other window. GNOME loads new extensions at login, so log out and back
in once. Without it, or on another desktop, the window is solid and everything else works the same.

Every option is listed by `bash install.sh --help`: skip the packages, skip the touchpad-access step, skip the service,
skip the extension, or only check.

## Install on Windows 11

1. Download [`TouchPadPlus-setup.exe`](https://github.com/dem-bijan/touchpadplus/releases/latest/download/TouchPadPlus-setup.exe)
   (also on the [Releases](https://github.com/dem-bijan/touchpadplus/releases) page).
2. Run it and follow the wizard. Leave "Start TouchPad+ when I sign in to Windows" ticked.
3. Open **TouchPad+** from the Start menu to choose what each edge does.

Windows may stop the first run with a blue "Windows protected your PC" box. That is SmartScreen being careful about a
program from a publisher it does not know: the installer is not signed with a paid certificate. Choose **More info**, then
**Run anyway**. The same code is on this page, and `TouchPadPlus-setup.exe` is built from it by the workflow in
`.github/workflows`, so you can check what you are running.

**You need** Windows 11 (Windows 10 version 1809 or newer may work) and a *Precision Touchpad*, which nearly every laptop
from the last several years has. Settings > Bluetooth & devices > Touchpad says "Your PC has a precision touchpad" if
yours is one.

**It installs for your user only.** No administrator rights and no UAC prompt: the program goes in
`%LocalAppData%\Programs\TouchPad+`, with a Start menu entry and, if you left it ticked, a start-at-sign-in entry. It
installs no driver and no Windows service, and nothing changes outside your own account. Remove it like any app, from
Settings > Apps > Installed apps; your settings in `%AppData%\TouchPad+` stay.

**Something not working?** Open **TouchPad+ check** from the Start menu. It checks the touchpad, volume, brightness, media
and the background program, and says what to do. The program's log is `%LocalAppData%\TouchPad+\touchpadplus.log`.

How the edges work on Windows, where it differs from Linux:

- **Volume** presses the keyboard's own volume keys, so you get Windows' usual volume pop-up (2% a step).
- **Brightness** works on a laptop's own screen. An external monitor has no brightness control Windows can use.
- **Media seek** moves any player that shows up in Windows' media controls (the pop-up with the volume, and the lock
  screen), such as a video or music tab in a browser, or Spotify, when it is playing. Whether a player allows seeking is up
  to the player.
- **Freeze pointer** holds the cursor still while you slide. Windows does not let a program take the touchpad over, so
  TouchPad+ pins the cursor to the spot instead; it can shift a pixel or two at the very start of a slide.

**This version is new.** The installer, the settings window and the code that talks to Windows have been run in automated
tests, and the code that turns touchpad data into touches is tested with simulated touchpad reports. It has not yet been
tried against many real touchpads, so if an edge does not respond, `TouchPad+ check` output in an issue is exactly what is
needed.

## Settings

The window has one card per edge (what it does, how much one full slide changes, how deep the edge zone is, whether the
pointer freezes) and a switch for running in the background; on Linux also the glass appearance. Everything is stored in
`~/.config/touchpadplus/config.toml` (on Windows `%AppData%\TouchPad+\config.toml`), which you can edit by hand; the
background program notices changes within a second.
[`config.example.toml`](config.example.toml) lists every key with its default.

How a slide is recognised: a touch that starts inside an edge strip and travels along it becomes a slide; travel across
the strip or a second finger cancels it. Palms are ignored. Sliding the full length of the touchpad changes the value by
the amount you set (100% by default, so one full slide goes from silent to full volume).

## How it works

The short version: TouchPad+ reads the touchpad directly (evdev on Linux, Windows' raw input on Windows), decides whether
a touch is an edge slide, and turns slides into volume, brightness or seek commands. It does not depend on your display
server, which is why it works on Wayland, where programs cannot watch the pointer. [docs/how-it-works.md](docs/how-it-works.md) walks through
the code, module by module, and explains the decisions behind it: how pointer lock works, how media players are found,
why there is a GNOME Shell extension, and how the Windows version differs. [packaging/README.md](packaging/README.md) describes each system file the installer
writes, for doing it by hand.

## What has been tried

The installer, the unit tests and the settings window were run on fresh installs of Ubuntu 22.04, 24.04 and 26.04,
Debian 12 and 13, Fedora 40 and 45, Arch Linux, openSUSE Tumbleweed and AlmaLinux 9 and 10 (AlmaLinux 10 has no X server
to open a window on, so there only the settings window's libraries were checked). The glass blur was run in a real GNOME
Shell, on every version from 46 to 51. A fresh install in a container has no touchpad, sound card or backlight, so those
parts were checked on one real laptop (Ubuntu 24.04, GNOME 46, Wayland, an I2C touchpad). Other desktops (KDE, Xfce) and
other touchpads have not been tried; if you try one, an issue with the output of `touchpadplus doctor` is the most useful
thing you can send.

The Windows version was built after the Linux one and checked differently: its unit tests, the Windows-only code (message
window, raw-input registration, pointer confinement, registry entries, mutex), the settings window in light and dark, and
the real installer (install, run, stop, uninstall) were run under Wine, which is a Windows-compatible layer, in Docker. The
same steps run on a real Windows runner in the GitHub workflow. Reading touch data from a real Precision Touchpad has not
been tried yet.

## Contributing

Bug reports, fixes and other distributions' quirks are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to run the
tests and how to try your change on fresh systems with Docker. To report a vulnerability, see [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE).
