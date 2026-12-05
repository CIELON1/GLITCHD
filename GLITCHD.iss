[Setup]
AppId={{1DD5D8F7-8E87-4F29-BABC-729FDDC6B3D7}
AppName=GLITCHD Desktop
AppVersion=1.1.0-preview
AppPublisher=GLITCHD
DefaultDirName={localappdata}\Programs\GLITCHD
DefaultGroupName=GLITCHD
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputDir=release
OutputBaseFilename=GLITCHD-Setup
SetupIconFile=glitchd.ico
UninstallDisplayIcon={app}\GLITCHD.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
#if defined(SignRelease)
SignTool=releaseSigner
SignedUninstaller=yes
#endif

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\GLITCHD\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\GLITCHD"; Filename: "{app}\GLITCHD.exe"
Name: "{autodesktop}\GLITCHD"; Filename: "{app}\GLITCHD.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GLITCHD.exe"; Description: "{cm:LaunchProgram,GLITCHD}"; Flags: nowait postinstall skipifsilent
