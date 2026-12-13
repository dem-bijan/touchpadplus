#!/usr/bin/env bash
# Builds the Windows app and its installer on Linux, with Wine in Docker: the same steps the GitHub workflow runs on
# Windows. Output: dist/windows/TouchPadPlus-<version>-setup.exe
#
#     bash dev/win/build-wine.sh
#
# Needs Docker. Pulls tobix/pywine (a Windows Python under Wine) and amake/innosetup (the Inno Setup compiler).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' touchpadplus/__init__.py)"
# The containers run as root; hand the results back to you, and clear a previous build the same way.
own() { docker run --rm -v "$PWD:/src" -w /src alpine sh -c "$1; chown -R $(id -u):$(id -g) dist build 2>/dev/null || true"; }
mkdir -p dist build
own "rm -rf dist/windows build/windows; mkdir -p dist/windows"

docker run --rm -v "$PWD:/src" -w /src tobix/pywine:3.12 bash -c '
    wine pip install -q pyinstaller sv-ttk 2>&1 | tail -1
    wine pyinstaller --noconfirm --distpath dist/windows --workpath build/windows packaging/windows/touchpadplus.spec 2>&1 | tail -4'
docker run --rm -v "$PWD:/work" amake/innosetup "/DAppVersion=$version" packaging/windows/touchpadplus.iss 2>&1 | tail -6
own true
ls -la dist/windows/*.exe
