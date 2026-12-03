; CoinBlock Launcher - Inno Setup script for CoinBlockLauncher-Setup.exe
;
; Build (Inno Setup 6):
;   iscc /DAppVersion=2026.12.03 packaging\CoinBlockLauncher.iss
; Expects dist\CoinBlockLauncher.exe (the PyInstaller onefile build) and writes
; Output\CoinBlockLauncher-Setup.exe.
;
; * Per-user install: no admin rights, no UAC prompt. The program goes to
;   %LOCALAPPDATA%\Programs\CoinBlock Launcher.
; * Writes CoinBlockLauncher.installed next to the exe. With that marker the app keeps
;   its data (manifest, emulators, native_ports, user_files) in
;   %LOCALAPPDATA%\CoinBlock Launcher, never in the program folder, so updates and
;   reinstalls can't touch saves or settings.
; * The uninstaller removes the program, then asks whether to delete that data folder
;   too (default: keep it). A silent uninstall always keeps it.
; * Ships no games, ROMs, BIOS, keys or artwork.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "CoinBlock Launcher"
#define AppExe "CoinBlockLauncher.exe"
#define DataFolder "CoinBlock Launcher"

[Setup]
AppId={{80FCBD30-E246-4371-BC3F-895A28F92BD7}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=martinnicev
AppPublisherURL=https://github.com/martinnicev/CoinBlockLauncher
AppSupportURL=https://github.com/martinnicev/CoinBlockLauncher/issues
AppUpdatesURL=https://github.com/martinnicev/CoinBlockLauncher/releases
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\Output
OutputBaseFilename=CoinBlockLauncher-Setup
SetupIconFile=..\assets\coinblock.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
LicenseFile=..\LICENSE
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} setup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Dirs]
Name: "{localappdata}\{#DataFolder}"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; things the app or its updater leave in the program folder
Type: filesandordirs; Name: "{app}\_previous_version"
Type: files; Name: "{app}\CoinBlockLauncher.installed"

[Code]
const
  MarkerName = 'CoinBlockLauncher.installed';

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { the marker tells CoinBlockLauncher.exe it is installed: data goes to %LOCALAPPDATA% }
  if CurStep = ssPostInstall then
    SaveStringToFile(ExpandConstant('{app}\') + MarkerName,
      'Installed by CoinBlockLauncher-Setup.exe {#AppVersion}' + #13#10 +
      'Data folder: ' + ExpandConstant('{localappdata}\{#DataFolder}') + #13#10, False);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Data := ExpandConstant('{localappdata}\{#DataFolder}');
    if not DirExists(Data) then
      Exit;
    { a silent uninstall (also used by tests and updates) never deletes the player's data }
    if UninstallSilent then
      Exit;
    if MsgBox('Also delete your CoinBlock Launcher data?' + #13#10 + #13#10 +
              Data + #13#10 + #13#10 +
              'This folder holds your settings, linked games, saves kept by CoinBlock Launcher, ' +
              'and the emulators and PC ports it downloaded. Your own game files elsewhere are not touched.' + #13#10 + #13#10 +
              'Choose No to keep it (a reinstall picks it up again).',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(Data, True, True, True);
  end;
end;
