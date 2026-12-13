; Inno Setup script for the TouchPad+ installer. Build with (version from touchpadplus/__init__.py):
;     iscc /DAppVersion=0.1.0 packaging\windows\touchpadplus.iss
; Needs the PyInstaller output in dist\windows\touchpadplus (see touchpadplus.spec).
#ifndef AppVersion
  #error Pass the version: iscc /DAppVersion=0.1.0 touchpadplus.iss
#endif

[Setup]
; Never change AppId: it is how a newer installer recognises (and replaces) an installed copy.
AppId={{DA8C83E9-54C1-4296-A849-79AE638B229B}
AppName=TouchPad+
AppVersion={#AppVersion}
AppVerName=TouchPad+ {#AppVersion}
AppPublisher=TouchPad+ contributors
; Installs for the current user, in %LocalAppData%\Programs: no administrator rights, no UAC prompt.
PrivilegesRequired=lowest
DefaultDirName={autopf}\TouchPad+
DisableProgramGroupPage=yes
DisableDirPage=auto
LicenseFile=..\..\LICENSE
SetupIconFile=touchpadplus.ico
UninstallDisplayIcon={app}\TouchPad+.exe
UninstallDisplayName=TouchPad+
OutputDir=..\..\dist\windows
OutputBaseFilename=TouchPadPlus-{#AppVersion}-setup
Compression=lzma2/ultra
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=yes

[Tasks]
Name: "autostart"; Description: "Start TouchPad+ when I sign in to Windows"; Flags: checkedonce

[Files]
Source: "..\..\dist\windows\touchpadplus\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs
Source: "..\..\config.example.toml"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\TouchPad+"; Filename: "{app}\TouchPad+.exe"
Name: "{autoprograms}\TouchPad+ check"; Filename: "{cmd}"; Parameters: "/k ""{app}\touchpadplus.exe"" doctor"; \
    IconFilename: "{app}\TouchPad+.exe"; Comment: "Shows what works on this PC"

[Registry]
; The same entry the settings window's "Run in the background" switch writes; removed again on uninstall.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "TouchPad+"; \
    ValueData: """{app}\TouchPad+.exe"" --background"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\TouchPad+.exe"; Parameters: "--background"; Flags: nowait runasoriginaluser; Tasks: autostart
Filename: "{app}\TouchPad+.exe"; Description: "Open TouchPad+ settings"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
; The log is ours to clean up; the settings in %AppData%\TouchPad+ are yours and stay.
Type: filesandordirs; Name: "{localappdata}\TouchPad+"

[UninstallRun]
Filename: "{app}\touchpadplus.exe"; Parameters: "--stop"; RunOnceId: "StopTouchPad"; Flags: runhidden

[Code]
// An update replaces files a running copy is using, and the background copy has no window for Windows to close:
// ask it to quit first.
procedure StopRunningCopy();
var
  Code: Integer;
  Cli: String;
begin
  Cli := ExpandConstant('{app}\touchpadplus.exe');
  if FileExists(Cli) then
  begin
    Exec(Cli, '--stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Sleep(1000);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopRunningCopy();
  Result := '';
end;
