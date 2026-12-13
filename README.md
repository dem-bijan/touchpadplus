# TouchPad+

Slide a finger along the edge of your touchpad to control your computer.

- **Right edge:** volume
- **Left edge:** brightness
- **Bottom edge:** seek forward and back in whatever is playing (a video in the browser, Spotify, VLC; only a player that is actually playing)

While you slide, the pointer stays still and nothing gets clicked. A settings window lets you choose what each edge does,
how sensitive it is and how wide the edge is. Changes apply as you make them.

TouchPad+ is free software under the [MIT license](LICENSE). It runs entirely on your machine: no network access, no
accounts, no telemetry.

## Install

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

## What the installer changes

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

## Settings

The window has one card per edge (what it does, how much one full slide changes, how deep the edge zone is, whether the
pointer freezes), a switch for running in the background, and the glass appearance. Everything is stored in
`~/.config/touchpadplus/config.toml`, which you can edit by hand; the daemon notices changes within a second.
[`config.example.toml`](config.example.toml) lists every key with its default.

How a slide is recognised: a touch that starts inside an edge strip and travels along it becomes a slide; travel across
the strip or a second finger cancels it. Palms are ignored. Sliding the full length of the touchpad changes the value by
the amount you set (100% by default, so one full slide goes from silent to full volume).

## How it works

The short version: TouchPad+ reads the touchpad directly from the kernel (evdev), decides whether a touch is an edge
slide, and turns slides into volume, brightness or seek commands. It does not depend on your display server, which is why
it works on Wayland, where programs cannot watch the pointer. [docs/how-it-works.md](docs/how-it-works.md) walks through
the code, module by module, and explains the decisions behind it: how pointer lock works, how media players are found,
why there is a GNOME Shell extension. [packaging/README.md](packaging/README.md) describes each system file the installer
writes, for doing it by hand.

## What has been tried

The installer, the unit tests and the settings window were run on fresh installs of Ubuntu 22.04, 24.04 and 26.04,
Debian 12 and 13, Fedora 40 and 45, Arch Linux, openSUSE Tumbleweed and AlmaLinux 9 and 10 (AlmaLinux 10 has no X server
to open a window on, so there only the settings window's libraries were checked). The glass blur was run in a real GNOME
Shell, on every version from 46 to 51. A fresh install in a container has no touchpad, sound card or backlight, so those
parts were checked on one real laptop (Ubuntu 24.04, GNOME 46, Wayland, an I2C touchpad). Other desktops (KDE, Xfce) and
other touchpads have not been tried; if you try one, an issue with the output of `touchpadplus doctor` is the most useful
thing you can send.

## Contributing

Bug reports, fixes and other distributions' quirks are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to run the
tests and how to try your change on fresh systems with Docker. To report a vulnerability, see [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE).
