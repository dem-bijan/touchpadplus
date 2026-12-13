"""Volume, brightness and media seek on Windows.

Volume sends the keyboard's own volume keys, so Windows shows its usual volume pop-up and the change matches what the
keys do. Brightness uses the display's WMI interface, which exists on laptop screens (an external monitor has none).
Media seek asks Windows' media session service, the same one behind the lock-screen media controls, to move every
player that is playing; whether a player allows it is up to the player.
"""
from __future__ import annotations

import base64
import os
import subprocess
import sys

from .. import actions as shared

NO_WINDOW = 0x08000000
VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAE, 0xAF
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002
PERCENT_PER_KEY = 2   # what one press of a volume key changes

# Everything below runs in Windows PowerShell 5.1, which is part of Windows 11.
_AWAIT = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
$mgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
$mgr = Await ($mgrType::RequestAsync()) $mgrType
"""

BRIGHTNESS_PS = r"""
$ErrorActionPreference = 'Stop'
$cur = (Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness
$new = [Math]::Max(1, [Math]::Min(100, [int]$cur + (%(delta)d)))
Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Select-Object -First 1 |
    Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{ Timeout = [uint32]1; Brightness = [byte]$new } | Out-Null
Write-Output $new
"""

SEEK_PS = "$ErrorActionPreference = 'Stop'\n" + _AWAIT + r"""
$done = 0
foreach ($s in $mgr.GetSessions()) {
    if ([string]$s.GetPlaybackInfo().PlaybackStatus -ne 'Playing') { continue }
    $tl = $s.GetTimelineProperties()
    $age = [DateTimeOffset]::UtcNow - $tl.LastUpdatedTime
    if ($age.TotalSeconds -lt 0 -or $age.TotalHours -gt 12) { $age = [TimeSpan]::Zero }
    $ticks = ($tl.Position + $age).Ticks + (%(delta)d) * 10000000
    $ticks = [Math]::Max(0, [Math]::Min($tl.EndTime.Ticks, $ticks))
    if (Await ($s.TryChangePlaybackPositionAsync([long]$ticks)) ([bool])) { $done++ }
}
Write-Output $done
"""

BRIGHTNESS_GET_PS = r"""
$ErrorActionPreference = 'Stop'
(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness
"""

SESSIONS_PS = "$ErrorActionPreference = 'Stop'\n" + _AWAIT + r"""
foreach ($s in $mgr.GetSessions()) { '{0}|{1}' -f $s.SourceAppUserModelId, $s.GetPlaybackInfo().PlaybackStatus }
"""


def powershell():
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def run_powershell(script, timeout=15):
    """Run a script without a console window. Returns (ok, output)."""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    try:
        r = subprocess.run([powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-EncodedCommand", encoded], capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW if sys.platform == "win32" else 0)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr or r.stdout).strip()


def volume(units):
    from . import native
    user32 = native.api().user32
    key = VK_VOLUME_UP if units > 0 else VK_VOLUME_DOWN
    for _ in range(max(1, round(abs(units) / PERCENT_PER_KEY))):
        user32.keybd_event(key, 0, KEYEVENTF_EXTENDEDKEY, 0)
        user32.keybd_event(key, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
    return True


def brightness(units):
    ok, out = run_powershell(BRIGHTNESS_PS % {"delta": int(units)})
    return ok


def seek(units):
    ok, out = run_powershell(SEEK_PS % {"delta": int(units)}, timeout=20)
    return ok


ACTIONS = {"volume": shared._Chain("volume", volume), "brightness": shared._Chain("brightness", brightness),
           "seek": shared._Chain("seek", seek)}
