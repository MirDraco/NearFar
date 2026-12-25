; Build via installer/build.py; no per-user override or unrestricted directory selection.
#ifndef Broker
#error Use python installer/build.py
#endif
#define BrokerSHA GetSHA256OfFile(Broker)
#define VddPage "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/tag/26.12.3"
[Setup]
AppId={{47E34C81-75CF-44D3-91DB-A1D2C7419F75}
AppName=NearFar
AppVersion=0.1.7
VersionInfoVersion=0.1.7.0
AppVerName=NearFar 0.1.7 beta
AppPublisher=NearFar
DefaultDirName={commonpf64}\NearFar
UsePreviousAppDir=no
DisableDirPage=yes
DisableProgramGroupPage=yes
UsePreviousTasks=no
DisableWelcomePage=no
PrivilegesRequired=admin
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.22000
SetupMutex=Global\NearFar.Setup.47E34C81
AppMutex=Local\MirDisplaySwitch.Interactive
CloseApplications=no
RestartApplications=no
AlwaysRestart=no
RestartIfNeededByRun=no
AllowUNCPath=no
AllowRootDirectory=no
AllowNetworkDrive=no
RedirectionGuard=yes
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\NearFar.exe
OutputDir=..\release
OutputBaseFilename=NearFar-Setup-0.1.7
OutputManifestFile=NearFar-Setup-0.1.7.manifest.txt
ShowLanguageDialog=yes
SetupLogging=yes
[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"
[CustomMessages]
en.DesktopTask=Create a desktop shortcut
ko.DesktopTask=바탕 화면에 바로 가기 만들기
en.DriverPlan=Remote mode needs the official virtual display driver (MttVDD). NearFar does not include or install it.%n%nAfter copying NearFar, Setup checks whether the driver is working. If it is not, Setup shows where to get it and lets you check again. You can also install it later. Setup does not change drivers or your display layout.
ko.DriverPlan=원격 모드에는 공식 가상 화면 드라이버(MttVDD)가 필요합니다. NearFar에는 드라이버가 포함되어 있지 않으며 대신 설치하지도 않습니다.%n%nNearFar를 설치한 뒤 드라이버가 작동하는지 확인합니다. 준비되지 않았다면 받는 방법을 안내하고 다시 확인할 수 있습니다. 나중에 설치해도 됩니다. 설치 프로그램은 드라이버나 화면 배치를 바꾸지 않습니다.
en.DriverProgress=Checking the virtual display driver…
ko.DriverProgress=가상 화면 드라이버를 확인하는 중…
en.SafeDirectory=Setup stopped: the installation must use its protected Program Files directory. A writable owner, ACL, reparse point, unreadable path or custom destination is not accepted.
ko.SafeDirectory=설치를 중단했습니다. 보호된 Program Files 폴더만 사용할 수 있습니다. 사용자 쓰기 권한, 안전하지 않은 소유자, 연결된 경로, 읽기 오류 또는 변경된 위치를 확인하세요.
en.Running=Finish any pending display recovery and quit NearFar or an older display switcher from its notification-area icon. Setup does not close apps for you.
ko.Running=진행 중인 화면 복구를 마친 뒤, 알림 영역에서 NearFar 또는 이전 버전의 화면 전환 앱을 종료하세요. 설치 프로그램은 앱을 강제로 종료하지 않습니다.
en.Existing=Remote display ready. Your virtual display driver is working. Setup did not change the driver or your layout.
ko.Existing=원격 화면 준비 완료. 가상 화면 드라이버가 작동합니다. 드라이버와 화면 배치는 변경하지 않았습니다.
en.Blocked=Setup found an MttVDD device but could not confirm that it is working. The Setup log shows the reason. Leave the separate Parsec adapter alone.
ko.Blocked=MttVDD 장치를 찾았지만 정상 작동하는지 확인하지 못했습니다. 이유는 설치 로그에 있습니다. 별도의 Parsec 어댑터는 그대로 두세요.
en.Unbound=Windows lists an MttVDD device, but no driver is attached to it. Install the official driver, then check again.
ko.Unbound=Windows에 MttVDD 장치가 있지만 드라이버가 연결되어 있지 않습니다. 공식 드라이버를 설치한 뒤 다시 확인하세요.
en.NotReady=The driver is present, but Setup could not verify a usable virtual screen in your Windows session. Retry from the PC itself, open Setup normally, and check the log if it still fails.
ko.NotReady=드라이버는 있지만 현재 Windows 세션에서 사용할 수 있는 가상 화면을 확인하지 못했습니다. PC 앞에서 설치 파일을 일반 실행해 다시 확인하고, 계속 실패하면 로그를 확인하세요.
en.Untrusted=Setup could not verify its own driver checker. Do not relax Windows security settings. Check the Setup log.
ko.Untrusted=드라이버 확인 도구를 검증하지 못했습니다. Windows 보안 설정을 낮추지 말고 설치 로그를 확인하세요.
en.Incomplete=NearFar is installed. Remote display is not ready.
ko.Incomplete=NearFar 앱은 설치됐지만 원격 화면은 준비되지 않았습니다.
en.LogLocation=Setup log:
ko.LogLocation=설치 로그:
en.Restart=Windows or the driver reports a restart is needed. Save your work and restart manually when convenient, then check the adapter. Setup will not restart this computer.
ko.Restart=Windows 또는 드라이버가 재시작이 필요하다고 보고했습니다. 작업을 저장한 후 직접 재시작하고 장치를 확인하세요. 지금 자동으로 재시작하지 않습니다.
en.Failed=Setup could not check the virtual display driver. Check the Setup log.
ko.Failed=가상 화면 드라이버 상태를 확인하지 못했습니다. 설치 로그를 확인하세요.
en.Missing=The virtual display driver is not installed. Install the official driver, then check again.
ko.Missing=가상 화면 드라이버가 설치되어 있지 않습니다. 공식 드라이버를 설치한 뒤 다시 확인하세요.
en.MultipleDisplays=The driver is working, but it has more than one virtual display. NearFar supports one. Set the display count to 1 in Virtual Driver Control, then check again.
ko.MultipleDisplays=드라이버는 작동하지만 가상 화면이 두 개 이상입니다. NearFar는 한 개만 지원합니다. Virtual Driver Control에서 화면 수를 1로 바꾼 뒤 다시 확인하세요.
en.GuideReadyTitle=Virtual display driver ready
ko.GuideReadyTitle=가상 화면 드라이버 준비 완료
en.GuideReadySubtitle=You can open NearFar after closing Setup.
ko.GuideReadySubtitle=설치 프로그램을 닫은 뒤 NearFar를 실행하세요.
en.GuideTitle=Virtual display driver needed
ko.GuideTitle=가상 화면 드라이버가 필요합니다
en.GuideSubtitle=NearFar is installed. Remote mode needs one more step.
ko.GuideSubtitle=NearFar는 설치됐습니다. 원격 모드를 쓰려면 한 단계가 더 필요합니다.
en.GuideSteps=1. Select "Get the official driver" and download VirtualDriverControl-2.0.1-x64.exe under Assets.%n2. Open it and install the Virtual Display Driver.%n3. Return here and select "Check again".%n%nLeave the Parsec adapter as it is. To do this later, select Next. Local mode works without the driver.
ko.GuideSteps=1. ‘공식 VDD 받기’를 누르고 Assets에서 VirtualDriverControl-2.0.1-x64.exe를 받으세요.%n2. 파일을 열고 Virtual Display Driver를 설치하세요.%n3. 여기로 돌아와 ‘다시 확인’을 누르세요.%n%nParsec 어댑터는 그대로 두세요. 나중에 설치하려면 ‘다음’을 누르세요. 로컬 모드는 드라이버 없이도 쓸 수 있습니다.
en.GuideGet=Get the official driver
ko.GuideGet=공식 VDD 받기
en.GuideCheck=Check again
ko.GuideCheck=다시 확인
en.GuideOpenFailed=Could not open the browser. Go to:
ko.GuideOpenFailed=브라우저를 열지 못했습니다. 다음 주소로 이동하세요:
[Tasks]
Name: desktopicon; Description: "{cm:DesktopTask}"
[Files]
Source: "..\dist\NearFar\NearFar.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\NearFar\Readme-NearFar.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\NearFar\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\NearFar\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Broker}"; DestDir: "{app}\SetupSupport"; Flags: ignoreversion
Source: "notices\*"; DestDir: "{app}\licenses\installer"; Flags: ignoreversion recursesubdirs
; Setup copies from 0.1.0-0.1.2 only; installed drivers live elsewhere.
[InstallDelete]
Type: files; Name: "{app}\SetupSupport\MttVDD.inf"
Type: files; Name: "{app}\SetupSupport\MttVDD.dll"
Type: files; Name: "{app}\SetupSupport\mttvdd.cat"
Type: files; Name: "{app}\SetupSupport\vdd_settings.xml"
Type: files; Name: "{app}\SetupSupport\nefconc.exe"
Type: files; Name: "{app}\SetupSupport\pins.json"
Type: files; Name: "{app}\licenses\installer\nefcon*.txt"
Type: files; Name: "{app}\licenses\installer\VirtualDisplayDriver*.txt"
[Icons]
Name: "{commonprograms}\NearFar"; Filename: "{app}\NearFar.exe"; WorkingDir: "{app}"
Name: "{commondesktop}\NearFar"; Filename: "{app}\NearFar.exe"; WorkingDir: "{app}"; Tasks: desktopicon
[Code]
var DriverMessage: String; DriverFailure, NeedsDriver: Boolean;
  GuidePage: TWizardPage; GuideStatus, GuideSteps: TNewStaticText; GuideGet, GuideCheck: TNewButton;
type
  THandleInfo = record A,C1,C2,T1,T2,W1,W2,Vol,Hi,Lo,Links,IdxHi,IdxLo: LongWord; end;
  TWin32FindData = record A,C1,C2,T1,T2,W1,W2,SizeHi,SizeLo,R0,R1: LongWord; Name: array[0..259] of Char; Alt: array[0..13] of Char; end;
function OpenFileAttr(Path: String; Acc,Share,SA,Disp,Flags,Templ: LongWord): LongWord; external 'CreateFileW@kernel32.dll stdcall';
function InspectHandle(H: LongWord; var Info: THandleInfo): Boolean; external 'GetFileInformationByHandle@kernel32.dll stdcall';
function CloseFileHandle(H: LongWord): Boolean; external 'CloseHandle@kernel32.dll stdcall';
function FirstFile(Path: String; var Data: TWin32FindData): LongWord; external 'FindFirstFileW@kernel32.dll stdcall';
function NextFile(H: LongWord; var Data: TWin32FindData): Boolean; external 'FindNextFileW@kernel32.dll stdcall';
function CloseFind(H: LongWord): Boolean; external 'FindClose@kernel32.dll stdcall';
function Attr(Path: String): LongWord; external 'GetFileAttributesW@kernel32.dll stdcall';
function Security(Path: String; Kind, Info: LongWord; var Owner: LongWord; Group: LongWord; var Dacl: LongWord; Sacl: LongWord; var SD: LongWord): LongWord; external 'GetNamedSecurityInfoW@advapi32.dll stdcall';
function ParseSid(const S: String; var Sid: LongWord): Boolean; external 'ConvertStringSidToSidW@advapi32.dll stdcall';
function SameSid(A,B: LongWord): Boolean; external 'EqualSid@advapi32.dll stdcall';
procedure ReadLong(var D: LongWord; P, N: LongWord); external 'RtlMoveMemory@kernel32.dll stdcall';
procedure ReadWord(var D: Word; P, N: LongWord); external 'RtlMoveMemory@kernel32.dll stdcall';
procedure ReadByte(var D: Byte; P, N: LongWord); external 'RtlMoveMemory@kernel32.dll stdcall';
function FreeLocal(P: LongWord): LongWord; external 'LocalFree@kernel32.dll stdcall';
function GetAce(ACL, Index: LongWord; var Ace: LongWord): Boolean; external 'GetAce@advapi32.dll stdcall';
function IsSid(P: LongWord; const S: String): Boolean;
var T: LongWord;
begin
  Result:=False; if (P=0) or not ParseSid(S,T) then exit;
  try Result:=SameSid(P,T);
  finally FreeLocal(T); end;
end;
function AdminSid(P: LongWord): Boolean;
begin Result:=IsSid(P,'S-1-5-32-544') or IsSid(P,'S-1-5-18') or IsSid(P,'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'); end;
function ProtectedObject(const Path: String): Boolean;
var SD,Owner,Dacl,Ace,Mask: LongWord; Count: Word; I: Integer; Kind,Flags: Byte;
begin
  Result:=False;
  if Security(Path,1,5,Owner,0,Dacl,0,SD)<>0 then exit;
  try
    if (Dacl=0) or not AdminSid(Owner) then exit;
    ReadWord(Count,Dacl+4,2);
    for I:=0 to Integer(Count)-1 do begin
      if not GetAce(Dacl,I,Ace) then exit;
      ReadByte(Kind,Ace,1); ReadByte(Flags,Ace+1,1);
      if Kind=0 then begin
        ReadLong(Mask,Ace+4,4);
        if (Mask and $500D0156)<>0 then begin
          if not AdminSid(Ace+8) and not (IsSid(Ace+8,'S-1-3-0') and ((Flags and 8)<>0)) then exit;
        end;
      end else if Kind<>1 then exit;
    end;
    Result:=True;
  finally FreeLocal(SD); end;
end;
function HardLinks(Path: String): Integer;
var H: LongWord; Info: THandleInfo;
begin
  Result:=-1; H:=OpenFileAttr(Path,$80,7,0,3,$200000,0);
  if H=$FFFFFFFF then exit;
  try if InspectHandle(H,Info) then Result:=Integer(Info.Links); finally CloseFileHandle(H); end;
end;
function SafeTree(const Path: String; Depth: Integer): Boolean;
var A,E,H: LongWord; R: TWin32FindData; I: Integer; N: String;
begin
  Result:=False; if Depth>32 then exit;
  A:=Attr(Path); E:=DllGetLastError;
  if A=$FFFFFFFF then begin Result:=(E=2) or (E=3); exit; end;
  if ((A and $400)<>0) or not ProtectedObject(Path) then exit;
  if (A and $10)=0 then begin Result:=HardLinks(Path)=1;exit;end;
  H:=FirstFile(Path+'\*',R); E:=DllGetLastError;
  if H=$FFFFFFFF then begin Result:=E=2;exit;end;
  try repeat
    N:=''; for I:=0 to 259 do begin if R.Name[I]=#0 then break; N:=N+R.Name[I]; end;
    if (N<>'.') and (N<>'..') then if not SafeTree(Path+'\'+N,Depth+1) then exit;
  until not NextFile(H,R); Result:=DllGetLastError=18;
  finally CloseFind(H); end;
end;
function NoAppRunning: Boolean;
var Locator,Svc,Rows: Variant;
begin
  Result:=False;
  try
    Locator:=CreateOleObject('WbemScripting.SWbemLocator');
    Svc:=Locator.ConnectServer('.', 'root\cimv2');
    Rows:=Svc.ExecQuery('SELECT Name FROM Win32_Process WHERE Name="NearFar.exe" OR Name="MirDisplaySwitch.exe"');
    Result:=(Rows.Count=0) and not CheckForMutexes('Local\MirDisplaySwitch.Interactive');
  except Log('Process check unavailable'); end;
end;
function ValidTarget: Boolean;
var P: String;
begin
  P:=ExpandConstant('{commonpf64}');
  Result:=(CompareText(ExpandConstant('{app}'),P+'\NearFar')=0) and
    ((Attr(P) and $410)=$10) and ProtectedObject(P) and SafeTree(P+'\NearFar',0);
end;
function InitializeSetup: Boolean;
begin Result:=not WizardSilent; end;
function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result:=CustomMessage('DriverPlan');
  if MemoTasksInfo<>'' then Result:=Result+NewLine+NewLine+MemoTasksInfo;
end;
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result:=''; NeedsRestart:=False;
  if not NoAppRunning then Result:=CustomMessage('Running')
  else if not ValidTarget then Result:=CustomMessage('SafeDirectory');
end;
function Broker: String;
begin Result:=ExpandConstant('{app}\SetupSupport\NearFarInstall.exe'); end;
function CallBroker(const Verb: String; Original: Boolean): Integer;
var Code: Integer; Ok: Boolean;
begin
  Result:=15;
  if CompareText(GetSHA256OfFile(Broker),'{#BrokerSHA}')<>0 then begin
    Log('VDD helper hash mismatch'); Result:=16; exit;
  end;
  if Original then Ok:=ExecAsOriginalUser(Broker,Verb,ExtractFileDir(Broker),SW_HIDE,ewWaitUntilTerminated,Code)
  else Ok:=ExecAndLogOutput(Broker,Verb,ExtractFileDir(Broker),SW_HIDE,ewWaitUntilTerminated,Code,nil);
  Log('VDD helper '+Verb+': started='+IntToStr(Ord(Ok))+' result='+IntToStr(Code));
  if Ok then Result:=Code;
end;
function UserHook(const Flag: String): Integer;
var Code: Integer; Ok: Boolean;
begin
  Result:=-1;
  // Run-as-administrator launches have no original unelevated token. Never start the app then.
  if CallBroker('user-token',True)<>0 then exit;
  Ok:=ExecAsOriginalUser(ExpandConstant('{app}\NearFar.exe'),Flag,ExpandConstant('{app}'),SW_HIDE,ewWaitUntilTerminated,Code);
  Log('VDD original-user '+Copy(Flag,1,Pos(' ',Flag+' ')-1)+': started='+IntToStr(Ord(Ok))+' result='+IntToStr(Code));
  if Ok then Result:=Code;
end;
function Description(Code: Integer): String;
begin
  case Code of
    10: Result:='Missing'; 11: Result:='Blocked'; 12: Result:='Restart';
    16: Result:='Untrusted'; 19: Result:='Unbound';
    else Result:='Failed';
  end;
end;
procedure EnsureDriver;
var Code: Integer;
begin
  // Read-only: Setup never installs, binds or repairs a display driver.
  DriverFailure:=True;
  Code:=CallBroker('probe',False);
  NeedsDriver:=(Code=10) or (Code=19);
  if Code<>0 then begin DriverMessage:=CustomMessage(Description(Code)); exit; end;
  case UserHook('--check-driver-display') of
    0: begin DriverFailure:=False; DriverMessage:=CustomMessage('Existing'); end;
    3: DriverMessage:=CustomMessage('MultipleDisplays');
    else DriverMessage:=CustomMessage('NotReady');
  end;
end;
procedure CheckDriver;
begin
  try EnsureDriver; except DriverFailure:=True;NeedsDriver:=False;DriverMessage:=CustomMessage('Failed');Log(GetExceptionMessage); end;
  Log(DriverMessage);
end;
procedure ShowGuide;
begin
  if DriverFailure then begin
    GuidePage.Caption:=CustomMessage('GuideTitle'); GuidePage.Description:=CustomMessage('GuideSubtitle');
  end else begin
    GuidePage.Caption:=CustomMessage('GuideReadyTitle'); GuidePage.Description:=CustomMessage('GuideReadySubtitle');
  end;
  GuideStatus.Caption:=DriverMessage;
  WizardForm.AdjustLabelHeight(GuideStatus);
  // Install steps only help when no driver is attached; otherwise point to the log.
  if NeedsDriver then GuideSteps.Caption:=CustomMessage('GuideSteps')
  else GuideSteps.Caption:=CustomMessage('LogLocation')+' '+ExpandConstant('{log}');
  GuideSteps.Visible:=DriverFailure; GuideGet.Visible:=NeedsDriver; GuideGet.Enabled:=True;
  GuideCheck.Visible:=DriverFailure; GuideCheck.Enabled:=True;
  GuideSteps.Top:=GuideStatus.Top+GuideStatus.Height+ScaleY(12);
  WizardForm.AdjustLabelHeight(GuideSteps);
  GuideGet.Top:=GuideSteps.Top+GuideSteps.Height+ScaleY(12); GuideCheck.Top:=GuideGet.Top;
  if NeedsDriver then GuideCheck.Left:=GuideGet.Width+ScaleX(8) else GuideCheck.Left:=0;
end;
procedure GuideGetClick(Sender: TObject);
var Code: Integer; Opened: Boolean;
begin
  // Without the original user's token, Inno would open the browser as administrator.
  Opened:=False;
  try
    if CallBroker('user-token',True)=0 then
      Opened:=ShellExecAsOriginalUser('open','{#VddPage}','','',SW_SHOWNORMAL,ewNoWait,Code);
  except Log(GetExceptionMessage); end;
  if not Opened then MsgBox(CustomMessage('GuideOpenFailed')+#13#10+'{#VddPage}',mbInformation,MB_OK);
end;
procedure GuideCheckClick(Sender: TObject);
begin
  GuideGet.Enabled:=False; GuideCheck.Enabled:=False; WizardForm.NextButton.Enabled:=False;
  GuideStatus.Caption:=CustomMessage('DriverProgress'); GuideStatus.Update;
  try CheckDriver; finally WizardForm.NextButton.Enabled:=True; ShowGuide; end;
end;
procedure CreateGuide;
begin
  GuidePage:=CreateCustomPage(wpInstalling,CustomMessage('GuideTitle'),CustomMessage('GuideSubtitle'));
  GuideStatus:=TNewStaticText.Create(GuidePage);
  GuideStatus.Parent:=GuidePage.Surface; GuideStatus.AutoSize:=False; GuideStatus.WordWrap:=True;
  GuideStatus.Width:=GuidePage.SurfaceWidth; GuideStatus.Font.Style:=[fsBold];
  GuideSteps:=TNewStaticText.Create(GuidePage);
  GuideSteps.Parent:=GuidePage.Surface; GuideSteps.AutoSize:=False; GuideSteps.WordWrap:=True;
  GuideSteps.Width:=GuidePage.SurfaceWidth; GuideSteps.Caption:=CustomMessage('GuideSteps');
  GuideGet:=TNewButton.Create(GuidePage); GuideGet.Parent:=GuidePage.Surface;
  GuideGet.Caption:=CustomMessage('GuideGet'); GuideGet.Width:=ScaleX(170); GuideGet.Height:=WizardForm.NextButton.Height;
  GuideGet.OnClick:=@GuideGetClick;
  GuideCheck:=TNewButton.Create(GuidePage); GuideCheck.Parent:=GuidePage.Surface;
  GuideCheck.Caption:=CustomMessage('GuideCheck'); GuideCheck.Width:=ScaleX(120); GuideCheck.Height:=GuideGet.Height;
  GuideCheck.Left:=GuideGet.Width+ScaleX(8); GuideCheck.OnClick:=@GuideCheckClick;
end;
procedure InitializeWizard;
begin
  WizardForm.ReadyMemo.ScrollBars:=ssVertical;
  WizardForm.ReadyMemo.WordWrap:=True;
  CreateGuide;
end;
function ShouldSkipPage(PageID: Integer): Boolean;
begin Result:=(PageID=GuidePage.ID) and not DriverFailure; end;
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep=ssPostInstall then begin
    WizardForm.StatusLabel.Caption:=CustomMessage('DriverProgress');
    WizardForm.StatusLabel.Update;
    CheckDriver;
  end;
end;
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID=GuidePage.ID then ShowGuide;
  if CurPageID=wpFinished then begin
    if DriverFailure then
      WizardForm.FinishedLabel.Caption:=CustomMessage('Incomplete')+#13#10+#13#10+DriverMessage+#13#10+#13#10+CustomMessage('LogLocation')+' '+ExpandConstant('{log}')
    else WizardForm.FinishedLabel.Caption:=DriverMessage;
    WizardForm.AdjustLabelHeight(WizardForm.FinishedLabel);
  end;
end;
function GetCustomSetupExitCode: Integer;
begin if DriverFailure then Result:=20 else Result:=0; end;
function InitializeUninstall: Boolean;
begin Result:=NoAppRunning and ValidTarget; if not Result then MsgBox(CustomMessage('Running')+#13#10+CustomMessage('SafeDirectory'),mbError,MB_OK); end;
procedure RemoveStartupEntry(const Name, P: String);
var V: String;
begin
  if RegQueryStringValue(HKCU,'Software\Microsoft\Windows\CurrentVersion\Run',Name,V) and
     ((CompareText(V,'"'+P+'" --tray')=0) or ((Pos(' ',P)=0) and (CompareText(V,P+' --tray')=0))) then
    RegDeleteValue(HKCU,'Software\Microsoft\Windows\CurrentVersion\Run',Name);
end;
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var P: String;
begin
  if CurUninstallStep=usUninstall then begin
    P:=ExpandConstant('{app}\NearFar.exe');
    RemoveStartupEntry('NearFar',P);
    RemoveStartupEntry('MirDisplaySwitch',P);
  end;
end;
