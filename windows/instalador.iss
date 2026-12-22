; Instalador de Ranvi para Windows (Inno Setup 6). Lo genera windows\construir_windows.ps1 (que pasa /DVersion=...).
; Instala solo para la persona que lo ejecuta: no pide permisos de administrador.
#ifndef Version
  #define Version "1.0.0"
#endif
[Setup]
AppId={{6B0E3C1A-52A4-4C0B-9E55-7A4F1D2C9B10}
AppName=Ranvi_Asistente_IA
AppVersion={#Version}
AppPublisher=Ranvi Lab
DefaultDirName={autopf}\Ranvi_Asistente_IA
DefaultGroupName=Ranvi_Asistente_IA
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Ranvi_Asistente_IA-{#Version}-windows-setup
SetupIconFile=ranvi.ico
UninstallDisplayIcon={app}\Ranvi.exe
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
MinVersion=10.0

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "..\dist\Ranvi\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Ranvi_Asistente_IA"; Filename: "{app}\Ranvi.exe"
Name: "{autodesktop}\Ranvi_Asistente_IA"; Filename: "{app}\Ranvi.exe"; Tasks: icono

[Tasks]
Name: icono; Description: "Crear un acceso directo en el escritorio"
Name: inicio; Description: "Abrir Ranvi al iniciar sesión en Windows"; Flags: unchecked

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Ranvi_Asistente_IA"; ValueData: """{app}\Ranvi.exe"""; Flags: uninsdeletevalue; Tasks: inicio

[Run]
Filename: "{app}\Ranvi.exe"; Description: "Abrir Ranvi"; Flags: nowait postinstall skipifsilent
; Los datos de la persona (%APPDATA%\Ranvi_Asistente_IA) NO se borran al desinstalar.
