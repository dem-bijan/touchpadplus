# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/), and the project
uses [semantic versioning](https://semver.org/).

## [0.1.0]

First release.

### Added
- Windows 11 version with a standard installer (per user, no administrator rights): the same gestures through Windows'
  Raw Input, volume keys, display WMI and the media session service, a Tk settings window with the Windows 11 theme, and
  `touchpadplus.exe doctor`. It has been tested with simulated touchpad reports and under Wine, not yet on real hardware.
- Edge-slide gestures: right edge volume, left edge brightness, bottom edge media seek (only a player that is playing).
- Pointer lock: the cursor stays still and nothing is clicked while sliding on an edge.
- Settings window (GTK 4 and libadwaita, works from GTK 4.6 and libadwaita 1.1): per-edge action, sensitivity, edge width,
  pointer freeze, background service, glass appearance.
- Optional GNOME Shell extension (GNOME 46 to 51) that blurs the desktop behind the settings window.
- One installer for apt, dnf, pacman and zypper systems, also available as a single self-extracting file that can be piped
  from `curl`; `touchpadplus doctor` to check what works; `touchpadplus-uninstall`.
