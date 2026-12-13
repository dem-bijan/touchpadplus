# Builds the Windows installer: dist\windows\TouchPadPlus-<version>-setup.exe
#
#     powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
#
# Needs Python 3.9 or newer (64-bit) and Inno Setup 6 (https://jrsoftware.org/isinfo.php). The GitHub workflows run this.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..\..')

$version = (Select-String -Path 'touchpadplus\__init__.py' -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
if (-not $version) { throw 'cannot read the version from touchpadplus\__init__.py' }

$iscc = (Get-Command iscc -ErrorAction SilentlyContinue)
$compiler = if ($iscc) { $iscc.Source } else {
    @("$env:ProgramFiles\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
      "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $compiler) { throw 'Inno Setup 6 is not installed: https://jrsoftware.org/isdl.php' }

python -m pip install --quiet --upgrade pyinstaller sv-ttk
if ($LASTEXITCODE) { throw 'pip failed' }
Remove-Item -Recurse -Force 'dist\windows', 'build\windows' -ErrorAction SilentlyContinue
python -m PyInstaller --noconfirm --distpath dist\windows --workpath build\windows packaging\windows\touchpadplus.spec
if ($LASTEXITCODE) { throw 'PyInstaller failed' }
& $compiler "/DAppVersion=$version" packaging\windows\touchpadplus.iss
if ($LASTEXITCODE) { throw 'Inno Setup failed' }
Get-Item "dist\windows\TouchPadPlus-$version-setup.exe"
