"""Compile and measure the real Inno Ready memo and driver guide in both languages.

The fixture contains no production driver/app code or payload, runs unelevated,
and always blocks in PrepareToInstall. It does not install or edit settings.
"""
from pathlib import Path
import re
import subprocess
import tempfile

from build import HERE, ISCC, SCRATCH


VERIFY = r'''
function PrepareToInstall(var NeedsRestart: Boolean): String;
var Memo: TNewMemo; Bitmap: TBitmap; I, Lines, LogicalLines, TextHeight, Bottom: Integer;
    Status, Text: String;
begin
  NeedsRestart:=False;
  Result:='Test fixture: no installation';
  Memo:=WizardForm.ReadyMemo;
  Text:=UpdateReadyMemo('    ',#13#10,'','','','','',CustomMessage('DesktopTask'));
  Memo.Lines.Text:=Text;
  LogicalLines:=1;
  for I:=1 to Length(Text) do if Text[I]=#10 then LogicalLines:=LogicalLines+1;
  Lines:=SendMessage(Memo.Handle,$00BA,0,0); // EM_GETLINECOUNT, including soft wraps
  Bitmap:=TBitmap.Create;
  try
    Bitmap.Canvas.Font.Assign(Memo.Font);
    TextHeight:=Bitmap.Canvas.TextHeight('Ag')+2;
  finally
    Bitmap.Free;
  end;
  Status:='ok';
  if not Memo.WordWrap or (Memo.ScrollBars<>ssVertical) then Status:='horizontal clipping'
  else if Lines<=LogicalLines then Status:='no native word wrapping'
  else if Lines*TextHeight>Memo.Height-8 then Status:='default memo view clips vertically';
  // Measure the driver guide for each message it can show.
  DriverFailure:=True;
  for I:=0 to 7 do begin
    case I of
      0: DriverMessage:=CustomMessage('Missing'); 1: DriverMessage:=CustomMessage('Unbound');
      2: DriverMessage:=CustomMessage('Blocked'); 3: DriverMessage:=CustomMessage('Restart');
      4: DriverMessage:=CustomMessage('NotReady'); 5: DriverMessage:=CustomMessage('Failed');
      6: DriverMessage:=CustomMessage('Untrusted'); 7: DriverMessage:=CustomMessage('MultipleDisplays');
    end;
    NeedsDriver:=I<=1;
    ShowGuide;
    if (GuideGet.Visible<>NeedsDriver) or ((GuideSteps.Caption=CustomMessage('GuideSteps'))<>NeedsDriver) then Status:='wrong guidance';
    if GuidePage.Caption<>CustomMessage('GuideTitle') then Status:='wrong title';
    if GuideGet.Top+GuideGet.Height>Bottom then Bottom:=GuideGet.Top+GuideGet.Height;
    if (GuideStatus.Height<=0) or (GuideSteps.Top<GuideStatus.Top+GuideStatus.Height) or
       (GuideGet.Top<GuideSteps.Top+GuideSteps.Height) then Status:='guide controls overlap';
  end;
  if Bottom>GuidePage.SurfaceHeight then Status:='guide clips vertically';
  if ShouldSkipPage(GuidePage.ID) then Status:='guide skipped although the driver is missing';
  if GuideCheck.Left+GuideCheck.Width>GuidePage.SurfaceWidth then Status:='guide buttons clip';
  DriverFailure:=False; NeedsDriver:=False; DriverMessage:=CustomMessage('Existing'); ShowGuide;
  if (GuidePage.Caption<>CustomMessage('GuideReadyTitle')) or (GuidePage.Description<>CustomMessage('GuideReadySubtitle')) then Status:='stale title after success';
  if not ShouldSkipPage(GuidePage.ID) then Status:='guide shown although the driver works';
  SaveStringToFile('@@PROOF@@',Status+': guide '+IntToStr(Bottom)+'px of '+IntToStr(GuidePage.SurfaceHeight)+'px; memo '+IntToStr(Lines)+' lines, '+IntToStr(TextHeight)+'px per line in '+IntToStr(Memo.Height)+'px',False);
end;
'''


def main():
    source = (HERE / 'NearFar.iss').read_text(encoding='utf-8-sig')
    messages = source.split('[Languages]\n', 1)[1].split('[Tasks]\n', 1)[0]
    memo = 'function UpdateReadyMemo(' + source.split('function UpdateReadyMemo(', 1)[1].split('function PrepareToInstall', 1)[0]
    page = re.search(r'#define VddPage "([^"]+)"', source)[1]
    declared = 'var ' + source.split('[Code]\nvar ', 1)[1].split('type\n', 1)[0]
    guide = 'procedure ShowGuide;' + source.split('procedure ShowGuide;', 1)[1].split('procedure CurStepChanged(', 1)[0]
    # The fixture never opens a browser or inspects devices.
    stubs = ('procedure CheckDriver;\nbegin RaiseException(\'Unexpected driver check\'); end;\n'
             'function CallBroker(const Verb: String; Original: Boolean): Integer;\nbegin Result:=17; end;\n')
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH, prefix='wizard-ready-') as directory:
        folder = Path(directory)
        proof = folder / 'proof.txt'
        script = folder / 'fixture.iss'
        setup = ('[Setup]\nAppName=NearFar ready fixture\nAppVersion=1\nPrivilegesRequired=lowest\n'
                 'Uninstallable=no\nCreateAppDir=no\nOutputBaseFilename=Fixture\nOutputDir=.\nWizardStyle=modern\n')
        script.write_text(setup + '[Languages]\n' + messages + '[Code]\n' + declared + stubs + memo +
                          guide.replace('{#VddPage}', page) +
                          VERIFY.replace('@@PROOF@@', str(proof).replace("'", "''")), encoding='utf-8-sig')
        subprocess.run([ISCC, '/Q', script], cwd=folder, check=True)
        evidence = {}
        for locale in ('ko', 'en'):
            proof.unlink(missing_ok=True)
            code = subprocess.run([folder / 'Fixture.exe', '/VERYSILENT', '/SUPPRESSMSGBOXES',
                                   '/NORESTART', f'/LANG={locale}'], cwd=folder, timeout=25).returncode
            assert code == 7, f'Fixture must stop at PrepareToInstall, got {code}'
            evidence[locale] = proof.read_text(encoding='ascii')
        for locale, result in evidence.items():
            print(f'{locale}: {result}')
        assert all(result.startswith('ok:') for result in evidence.values()), evidence


if __name__ == '__main__':
    main()
