; Windows installer: adds the app to Settings > Apps (with Uninstall), the Start menu,
; and optionally the desktop. Built by build.ps1 with Inno Setup 6 (jrsoftware.org).
#define Name "YouTube Downloader"
#define Version "1.0.0"
#define Exe Name + ".exe"

[Setup]
; Never change AppId: Windows uses it to recognise updates of this same app
AppId={{F8A62048-41F3-419A-BDF0-B0B812D5AF6D}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
AppPublisher=Druminaa
DefaultDirName={autopf}\{#Name}
DefaultGroupName={#Name}
DisableProgramGroupPage=yes
; Installs for the current user without admin rights; the user may pick all users instead
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=LICENSE
SetupIconFile=build\logo.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Name}
WizardStyle=modern
Compression=lzma2/ultra64
SolidCompression=yes
OutputDir=release
OutputBaseFilename=YouTube-Downloader-Setup

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "release\{#Name}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
; Same AppUserModelID as ytdl_gui.py, so a pinned taskbar icon stays one icon
Name: "{group}\{#Name}"; Filename: "{app}\{#Exe}"; AppUserModelID: "Druminaa.YouTubeDownloader"
Name: "{autodesktop}\{#Name}"; Filename: "{app}\{#Exe}"; AppUserModelID: "Druminaa.YouTubeDownloader"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Exe}"; Description: "{cm:LaunchProgram,{#Name}}"; Flags: nowait postinstall skipifsilent
