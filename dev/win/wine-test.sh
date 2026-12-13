#!/usr/bin/env bash
# Builds the Windows installer and checks it under Wine in Docker: a Windows Python runs the unit tests and the
# Windows-only code, the settings window is opened, and the real setup.exe is installed, used and uninstalled.
# A container has no touchpad, so reading real touch data is the one thing this cannot show.
#
#     bash dev/win/wine-test.sh                 results: /tmp/touchpadplus-win-results/summary.txt
#     OUT=/some/dir bash dev/win/wine-test.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
OUT="${OUT:-/tmp/touchpadplus-win-results}"
mkdir -p "$OUT"; chmod 777 "$OUT"; rm -f "${OUT:?}"/*
bash dev/win/build-wine.sh
docker run --rm -v "$PWD:/src:ro" -v "$OUT:/out" tobix/pywine:3.12 bash /src/dev/win/container-test.sh
cat "$OUT/summary.txt"
echo "screenshots and summary: $OUT"
