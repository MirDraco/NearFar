"""Exercise the compiled Inno driver state machine with fake broker/user hooks.

Runs only an unelevated fixture that exits from InitializeSetup. No production
installer, app hook, native driver operation, registry write or display change.
"""
from pathlib import Path
import subprocess
import tempfile

from build import HERE, ISCC, SCRATCH


FIXTURE = r'''
var DriverMessage: String; DriverFailure, NeedsDriver: Boolean;
var Calls: String; ProbeCode, Checks: Integer;
var DisplayCode: Integer;

function CallBroker(const Verb: String; Original: Boolean): Integer;
begin
  Calls:=Calls+' '+Verb;
  if Verb='probe' then Result:=ProbeCode
  else RaiseException('Unexpected broker verb: '+Verb);
end;
function UserHook(const Flag: String): Integer;
begin
  if Flag='--check-driver-display' then begin
    Calls:=Calls+' display'; Result:=DisplayCode;
  end else RaiseException('Unexpected user hook: '+Flag);
end;
'''

CASES = r'''
procedure Check(ProbeValue, Display: Integer;
                const ExpectedCalls, ExpectedMessage: String; Incomplete: Boolean);
begin
  Calls:=''; ProbeCode:=ProbeValue;
  DisplayCode:=Display;
  EnsureDriver;
  if (Calls<>ExpectedCalls) or (DriverMessage<>CustomMessage(ExpectedMessage)) or
     (DriverFailure<>Incomplete) or
     (NeedsDriver<>((ExpectedMessage='Missing') or (ExpectedMessage='Unbound'))) then begin
    SaveStringToFile('@@PROOF@@','Failed '+ExpectedMessage+':'+Calls,False);
    RaiseException('Failed '+ExpectedMessage+':'+Calls+' / '+DriverMessage);
  end;
  Checks:=Checks+1;
end;

function InitializeSetup: Boolean;
begin
  Result:=False;
  Check(0,0,' probe display','Existing',False);
  Check(0,1,' probe display','NotReady',True);
  Check(0,-1,' probe display','NotReady',True);
  Check(0,3,' probe display','MultipleDisplays',True);
  Check(10,0,' probe','Missing',True); // Detect only: never install.
  Check(12,1,' probe','Restart',True);
  Check(11,0,' probe','Blocked',True);
  Check(15,0,' probe','Failed',True);
  Check(16,0,' probe','Untrusted',True);
  Check(18,0,' probe','Failed',True); // Unknown codes are never ready.
  Check(19,0,' probe','Unbound',True);
  SaveStringToFile('@@PROOF@@',IntToStr(Checks)+' wizard scenarios passed',False);
end;
'''


def main():
    source = (HERE / 'NearFar.iss').read_text(encoding='utf-8-sig')
    for forbidden in ("CallBroker('install'", "CallBroker('bind'", '--prepare-driver', '--finish-driver', 'bundle\\*'):
        assert forbidden not in source, f'Setup must only detect the driver, found: {forbidden}'
    messages = source.split('[Languages]\n', 1)[1].split('[Tasks]\n', 1)[0]
    driver_flow = 'function Description(' + source.split('function Description(', 1)[1].split('procedure CheckDriver;', 1)[0]
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH, prefix='wizard-flow-') as name:
        folder = Path(name)
        proof = folder / 'proof.txt'
        script = folder / 'fixture.iss'
        header = ('[Setup]\nAppName=NearFar wizard fixture\nAppVersion=1\nPrivilegesRequired=lowest\n'
                  'Uninstallable=no\nCreateAppDir=no\nOutputBaseFilename=Fixture\nOutputDir=.\n')
        script.write_text(header + '[Languages]\n' + messages + '[Code]\n' + FIXTURE +
                          driver_flow +
                          CASES.replace('@@PROOF@@', str(proof).replace("'", "''")), encoding='utf-8-sig')
        subprocess.run([ISCC, '/Q', script], check=True, cwd=folder)
        for language in ('en', 'ko'):
            proof.unlink(missing_ok=True)
            code = subprocess.run([folder / 'Fixture.exe', '/VERYSILENT', '/SUPPRESSMSGBOXES',
                                   '/NORESTART', f'/LANG={language}'], timeout=20, cwd=folder).returncode
            assert code == 1, f'Fixture must exit from InitializeSetup, got {code}'
            result = proof.read_text(encoding='ascii')
            assert result == '11 wizard scenarios passed', result
            print(f'{language}: {result}')


if __name__ == '__main__':
    main()
