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

[Icons]
Name: "{autoprograms}\Minecraft Server Client"; Filename: "{app}\MinecraftServerClientQt.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\Minecraft Server Client (Demo)"; Filename: "{app}\MinecraftServerClientQt.exe"; Parameters: "--demo"; WorkingDir: "{app}"

[Run]
Filename: "{app}\MinecraftServerClientQt.exe"; Description: "{cm:LaunchProgram,Minecraft Server Client}"; Flags: nowait postinstall skipifsilent
