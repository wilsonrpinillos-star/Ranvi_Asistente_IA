; Instalador de Ranvi para Windows (Inno Setup 6). Lo genera construir_windows.ps1 si Inno Setup está instalado.
[Setup]
AppName=Ranvi_Asistente_IA
AppVersion=1.0
DefaultDirName={autopf}\Ranvi_Asistente_IA
DefaultGroupName=Ranvi_Asistente_IA
OutputDir=..\dist
OutputBaseFilename=Ranvi_Asistente_IA_Instalador
PrivilegesRequired=lowest
Compression=lzma2
SolidCompression=yes

[Files]
Source: "..\dist\Ranvi\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Ranvi_Asistente_IA"; Filename: "{app}\Ranvi.exe"
Name: "{autodesktop}\Ranvi_Asistente_IA"; Filename: "{app}\Ranvi.exe"; Tasks: icono

[Tasks]
Name: icono; Description: "Crear un acceso directo en el escritorio"

[Run]
Filename: "{app}\Ranvi.exe"; Description: "Abrir Ranvi"; Flags: nowait postinstall skipifsilent
