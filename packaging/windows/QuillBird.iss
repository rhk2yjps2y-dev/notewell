; Inno Setup script for the QuillBird Windows installer.
;   iscc /DAppVersion=0.1.0 packaging\windows\QuillBird.iss
; Expects the PyInstaller output in dist\QuillBird\.

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{6B0E2C7A-9C1D-4E6B-9F3E-2A7C5D8B4F10}
AppName=QuillBird
AppVersion={#AppVersion}
AppPublisher=QuillBird
AppPublisherURL=https://quillbird.github.io
DefaultDirName={autopf}\QuillBird
DefaultGroupName=QuillBird
DisableProgramGroupPage=yes
; Per-user install: no administrator rights needed.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist
OutputBaseFilename=QuillBird-{#AppVersion}-Windows-Setup
SetupIconFile=..\icons\QuillBird.ico
UninstallDisplayIcon={app}\QuillBird.exe
; Once a lawyer has finalised legal/EULA.md, export it as legal\EULA.txt and uncomment:
; LicenseFile=..\..\legal\EULA.txt
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\QuillBird\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\QuillBird"; Filename: "{app}\QuillBird.exe"
Name: "{autodesktop}\QuillBird"; Filename: "{app}\QuillBird.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\QuillBird.exe"; Description: "Start QuillBird"; Flags: nowait postinstall skipifsilent

; Patient data in %LOCALAPPDATA%\QuillBird is kept on uninstall on purpose, so reinstalling
; doesn't lose visits. Delete that folder to remove all data.
