#!/bin/bash
# Runs inside the tobix/pywine container (see wine-test.sh): the Windows build checked under Wine.
export WINEDEBUG=-all PYTHONDONTWRITEBYTECODE=1
Xvfb :77 -screen 0 1280x800x24 >/dev/null 2>&1 &
sleep 3
export DISPLAY=:77
W() { timeout "${T:-120}" wine "$@" 2>/dev/null; }
P=/opt/wineprefix/drive_c
OUT=/out; mkdir -p "$OUT"
say() { echo "$*" | tee -a "$OUT/summary.txt"; }
: > "$OUT/summary.txt"
cd /src || exit 1
wine pip install -q sv-ttk pillow >/dev/null 2>&1

say "== unit tests on a Windows Python (3.12, win32)"
timeout 300 wine python -m unittest tests.test_win tests.test_gestures tests.test_compat 2>&1 | grep -E '^(Ran|OK|FAILED|ERROR|FAIL)' | tee -a "$OUT/summary.txt"

say "== the Windows-only code, run for real"
T=120 W python dev/win/native-check.py | grep -E "^(PASS|FAIL|ALL|FAILED)" | tee -a "$OUT/summary.txt"

say "== the settings window (light and dark)"
for mode in light dark; do
    T=120 W python dev/win/gui-shot.py 'Z:\out' $mode | grep -E "^(FAIL|ALL|FAILED)" | sed "s/^/[$mode] /" | tee -a "$OUT/summary.txt"
done

SETUP="$(find /src/dist/windows -name 'TouchPadPlus-*-setup.exe' | head -1)"
say "== installer: $(basename "$SETUP")"
T=180 W "Z:$SETUP" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR='C:\TP' /LOG='C:\setup.log'; say "setup exit status: $?"
sleep 3
say "installed files: $(find "$P/TP" -maxdepth 1 -mindepth 1 -printf '%f ')"
say "version: $(W 'C:\TP\touchpadplus.exe' --version)"
say "autostart: $(W reg query 'HKCU\Software\Microsoft\Windows\CurrentVersion\Run' | grep -i touch | sed 's/  */ /g')"
say "uninstall entry: $(W reg query 'HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall' /s | grep -E 'DisplayName|Publisher' | sed 's/  */ /g' | tr '\n' ';')"
say "start menu: $(find "$P/users" -iname '*TouchPad*.lnk' -printf '%f;')"
say "background after install: $(W 'C:\TP\touchpadplus.exe' doctor | grep Background | sed 's/  */ /g')"
say "background log: $(tail -1 $P/users/*/AppData/Local/TouchPad+/touchpadplus.log)"
W 'C:\TP\touchpadplus.exe' --stop >/dev/null; sleep 2
say "after --stop: $(W 'C:\TP\touchpadplus.exe' doctor | grep Background | sed 's/  */ /g')"
T=120 W 'C:\TP\unins000.exe' /VERYSILENT /SUPPRESSMSGBOXES; sleep 3
say "after uninstall: app folder $([ -e "$P/TP" ] && echo STILL THERE || echo gone); autostart entries $(W reg query 'HKCU\Software\Microsoft\Windows\CurrentVersion\Run' | grep -ci touch); data folders left: $(find "$P/users" -type d -name 'TouchPad+' -path '*Local*' | wc -l)"
wineserver -k 2>/dev/null
echo FINISHED >> "$OUT/summary.txt"
