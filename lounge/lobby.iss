; Build with Inno Setup 6 (free): open this file and press Compile, or run: iscc lobby.iss
; Run build.bat first so dist\Lobby exists.
[Setup]
AppName=Lobby
AppVersion=1.0
AppPublisher=Lobby
DefaultDirName={autopf}\Lobby
DefaultGroupName=Lobby
OutputDir=installer
OutputBaseFilename=LobbySetup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes

[Files]
Source: "dist\Lobby\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autodesktop}\Lobby"; Filename: "{app}\Lobby.exe"; WorkingDir: "{app}"
Name: "{group}\Lobby"; Filename: "{app}\Lobby.exe"; WorkingDir: "{app}"
Name: "{userstartup}\Lobby"; Filename: "{app}\Lobby.exe"; WorkingDir: "{app}"; Tasks: autostart

[Tasks]
Name: "autostart"; Description: "Start Lobby when Windows starts"; Flags: unchecked

[Run]
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""Lobby"" dir=in action=allow program=""{app}\Lobby.exe"" enable=yes profile=private"; Flags: runhidden
Filename: "{app}\Lobby.exe"; Description: "Start Lobby now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Lobby"""; Flags: runhidden
; Uninstall leaves %APPDATA%\Lobby (database, backups, exports) untouched on purpose.
