; Inno Setup script for the VieNeu-TTS wrapper app (CPU build).
; Compile: "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" packaging\installer.iss

#define AppName "VieNeu TTS"
#define AppVersion "1.0.0"
#define AppExe "VieNeuTTS.exe"

; Overridable from the command line, e.g.
;   ISCC /DSourceDir=..\dist\VieNeuTTS /DOutBase=VieNeuTTS-Setup-1.0.0-lite installer.iss
#ifndef SourceDir
  #define SourceDir "..\dist\VieNeuTTS"
#endif
#ifndef OutBase
  #define OutBase "VieNeuTTS-Setup-1.0.0"
#endif

[Setup]
AppId={{7C1F2E4A-9B3D-4A6E-8C21-5D7E9F1B2A34}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=VieNeu-TTS wrapper
DefaultDirName={autopf}\VieNeuTTS
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Per-user install: no UAC prompt, no admin rights needed.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\release
OutputBaseFilename={#OutBase}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExe}
DisableDirPage=auto
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
