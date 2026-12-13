# Security

TouchPad+ runs as your own user and does not use the network. The one security-relevant thing it sets up is access to input
devices, so that is where to look.

## What the installer grants

A udev rule (`/etc/udev/rules.d/70-touchpadplus.rules`) gives whoever is logged in at the machine access to touchpads and
to `/dev/uinput`. Creating a virtual input device through `/dev/uinput` is how pointer lock works, but it also means any
program you run can create keyboard and mouse input. This is the same trade-off other input tools make. If you do not want
it, install with `bash install.sh --no-system`: the gestures work, but the pointer moves while you slide.
`touchpadplus-uninstall` removes the rule.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use the repository's **Security** tab, then **Report a
vulnerability**, which sends the report privately to the maintainers. Include what you found, how to reproduce it and what
you think it allows. You will get an answer as soon as someone can look at it.

## Supported versions

Only the latest release gets fixes.
