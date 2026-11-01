[Setup]
#ifndef AppVersion
#define AppVersion "2.0.0"
#endif
; NOTE: The value of AppId uniquely identifies this application.
AppId={{5D2B4A1D-7C38-4E82-9B11-F5E245228D91}
AppName=Password Vault
AppVersion={#AppVersion}
AppMutex=PasswordVaultSingleInstance
CloseApplications=yes
ArchitecturesInstallIn64BitMode=x64
; Code signing (set up signtool in Inno Setup, then enable):
; SignTool=signtool
AppPublisher=Dishant
AppPublisherURL=https://github.com/Dishant8127
AppSupportURL=https://github.com/Dishant8127
AppUpdatesURL=https://github.com/Dishant8127
DefaultDirName={autopf}\Password Vault
DisableProgramGroupPage=yes
; The setup icon should match your app icon
SetupIconFile=assets\app_icon.ico
; Settings (Add/Remove Programs) display configurations
UninstallDisplayName=Password Vault
UninstallDisplayIcon={app}\Password_Vault.exe
; Where to put the final Setup.exe
OutputDir=dist
OutputBaseFilename=Password Vault
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Copy all files from the PyInstaller output folder to the installation directory
Source: "dist\Password_Vault\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; NOTE: Don't use "Flags: ignoreversion" on any shared system files

[Icons]
; Create start menu shortcut
Name: "{autoprograms}\Password Vault"; Filename: "{app}\Password_Vault.exe"; IconFilename: "{app}\_internal\assets\app_icon.ico"
; Create desktop shortcut if selected
Name: "{autodesktop}\Password Vault"; Filename: "{app}\Password_Vault.exe"; IconFilename: "{app}\_internal\assets\app_icon.ico"; Tasks: desktopicon

[Run]
; Run the app after installation finishes
Filename: "{app}\Password_Vault.exe"; Description: "{cm:LaunchProgram,Password Vault}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  { The updater runs Setup silently. Restart the updated app after the files
    have been replaced; normal interactive setup keeps its launch checkbox. }
  if (CurStep = ssPostInstall) and WizardSilent then
  begin
    ShellExecAsOriginalUser(
      '',
      ExpandConstant('{app}\Password_Vault.exe'),
      '',
      ExpandConstant('{app}'),
      SW_SHOWNORMAL,
      ewNoWait,
      ResultCode
    );
  end;
end;
