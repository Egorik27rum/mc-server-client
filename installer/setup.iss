#ifndef AppVersion
  #error AppVersion must be passed to ISCC
#endif

[Setup]
AppId=MinecraftServerClientQt
AppName=Minecraft Server Client
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Minecraft Server Client
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0.17763
DisableProgramGroupPage=yes
DisableDirPage=yes
SetupIconFile=..\mc_client\assets\app.ico
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\MinecraftServerClientQt.exe
OutputDir=..\dist
OutputBaseFilename=MinecraftServerClient-Setup-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "..\dist\MinecraftServerClientQt\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: files; Name: "{autoprograms}\Minecraft Server Client (Demo).lnk"

[Icons]
Name: "{autoprograms}\Minecraft Server Client"; Filename: "{app}\MinecraftServerClientQt.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\Minecraft Server Client Setup"; Filename: "{app}\MinecraftServerClientQt.exe"; Parameters: "--setup"
Name: "{autodesktop}\Minecraft Server Client"; Filename: "{app}\MinecraftServerClientQt.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\MinecraftServerClientQt.exe"; Description: "{cm:LaunchProgram,Minecraft Server Client}"; Flags: nowait postinstall skipifsilent
