; Builds the Windows installer with Inno Setup 7. scripts/build_release.py runs this after PyInstaller.

[Setup]
AppId={{6E0C5C0A-52B1-4B0E-9C77-0D1A5E3F8B24}
AppName=Laze
AppVersion={#Version}
AppPublisher=Joegramming
AppPublisherURL=https://github.com/Joegramming/laze
; One fixed folder that only admins can change: the firewall rule trusts whatever is at this path.
PrivilegesRequired=admin
DefaultDirName={commonpf64}\Laze
DisableDirPage=yes
UsePreviousAppDir=no
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 11
MinVersion=10.0.22000
; The lock in agent/main.py. The zip version holds it too.
AppMutex=Local\Laze
OutputDir=dist
OutputBaseFilename=laze-{#Version}-setup
SetupIconFile=build\laze\laze.ico
UninstallDisplayIcon={app}\Laze.exe
WizardStyle=modern
SolidCompression=yes

[InstallDelete]
; Libraries that only the old version had
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Laze\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Laze"; Filename: "{app}\Laze.exe"

[Run]
; As the person who started the installer, never as admin
Filename: "{app}\Laze.exe"; Description: "Start Laze"; Flags: postinstall nowait skipifsilent runasoriginaluser; Check: RuleAdded

[Code]
var
  RuleWasAdded: Boolean;

function RuleAdded: Boolean;
begin
  Result := RuleWasAdded;
end;

function Firewall(Command: String): Boolean;
var
  Code: Integer;
begin
  Result := Exec(ExpandConstant('{sys}\netsh.exe'), 'advfirewall firewall ' + Command, '', SW_HIDE,
    ewWaitUntilTerminated, Code) and (Code = 0);
end;

{ Every inbound rule for Laze.exe: old copies of ours, and any block Windows added, which would beat ours. }
procedure RemoveRules;
begin
  Firewall(ExpandConstant('delete rule name=all dir=in program="{app}\Laze.exe"'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then
    Exit;
  RemoveRules;
  RuleWasAdded := Firewall(ExpandConstant('add rule name="Laze" dir=in action=allow program="{app}\Laze.exe"' +
    ' protocol=TCP localport=8765 remoteip=localsubnet profile=any'));
  if not RuleWasAdded then
    SuppressibleMsgBox('Laze is installed, but Windows refused its firewall rule, so your phone can''t reach it.' + #13#10#13#10 +
      'Run this installer again before you start Laze.', mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Folder: String;
begin
  if CurUninstallStep = usUninstall then
    RemoveRules;
  if CurUninstallStep <> usPostUninstall then
    Exit;
  { If someone else's admin password was used, this is that person's folder. }
  Folder := ExpandConstant('{localappdata}\Laze');
  if not DirExists(Folder) then
    SuppressibleMsgBox('Laze found no paired phones or log for the Windows account ' + GetUserNameString + '.' + #13#10#13#10 +
      'If you used Laze from another account, they are still in %LOCALAPPDATA%\Laze there.', mbInformation, MB_OK, IDOK)
  else if SuppressibleMsgBox('Also delete your paired phones and Laze''s log?' + #13#10#13#10 +
      'If you keep them, your phones stay paired when you install Laze again.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
    if not DelTree(Folder, True, True, True) then
      SuppressibleMsgBox('Some files couldn''t be deleted. They are in ' + Folder, mbError, MB_OK, IDOK);
end;
