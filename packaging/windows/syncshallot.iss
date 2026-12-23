[Setup]
AppId={{81FD3712-4F22-4733-9A91-04D87E2951F2}
AppName=SyncShallot
AppVersion={#AppVersion}
AppPublisher=René Timmermans
AppPublisherURL=https://github.com/rene-timmermans/SyncShallot
DefaultDirName={localappdata}\Programs\SyncShallot
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\..\LICENSE
SetupIconFile=syncshallot.ico
UninstallDisplayIcon={app}\SyncShallot.exe
OutputDir=..\..\dist
OutputBaseFilename=syncshallot-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[InstallDelete]
; Program files of an older version that the new one no longer contains.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\SyncShallot\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\SyncShallot"; Filename: "{app}\SyncShallot.exe"

[Run]
Filename: "{app}\SyncShallot.exe"; Description: "{cm:LaunchProgram,SyncShallot}"; Flags: nowait postinstall skipifsilent
