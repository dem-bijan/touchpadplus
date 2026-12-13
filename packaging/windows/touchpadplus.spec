# PyInstaller recipe for the Windows build. Run from the repository root:
#
#     pyinstaller --noconfirm --distpath dist/windows --workpath build/windows packaging/windows/touchpadplus.spec
#
# It makes one folder with two programs that share everything else:
#   TouchPad+.exe     no console window: the settings window, and the background copy (--background)
#   touchpadplus.exe  a console program for `doctor`, `--stop` and `--version`
import os

from PyInstaller.utils.hooks import collect_data_files

here = os.path.abspath(SPECPATH)
root = os.path.abspath(os.path.join(here, "..", ".."))
icon = os.path.join(here, "touchpadplus.ico")

a = Analysis(
    [os.path.join(here, "entry.py")],
    pathex=[root],
    datas=collect_data_files("sv_ttk"),            # the Windows 11 theme of the settings window
    hiddenimports=["sv_ttk"],
    # Linux-only parts are never imported on Windows; keep them out of the bundle.
    excludes=["gi", "touchpadplus.device", "touchpadplus.passthrough", "touchpadplus.gui", "touchpadplus.glass"],
)
pyz = PYZ(a.pure)

windowed = EXE(pyz, a.scripts, [], exclude_binaries=True, name="TouchPad+", console=False, icon=icon)
console = EXE(pyz, a.scripts, [], exclude_binaries=True, name="touchpadplus", console=True, icon=icon)
COLLECT(windowed, console, a.binaries, a.datas, name="touchpadplus")
