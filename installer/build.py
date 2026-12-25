"""Build with Microsoft's installed x64 tools and a local, authenticated Inno 6.7.4.
No installation, elevation, network requests, device changes or app launch.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRATCH = ROOT/'.build/installer'
# Optional local toolchain folder, ignored by Git.
TOOLS = ROOT/'.tools'
ISCC = TOOLS/'inno/ISCC.exe'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def compile_native(tmp, source, name):
    vswhere = Path(os.environ['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe'
    vs = subprocess.check_output([vswhere, '-latest','-products','*','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath'],encoding='utf-8-sig').strip()
    vc = Path(vs)/'VC/Auxiliary/Build/vcvars64.bat'
    if not vc.is_file():
        raise SystemExit('Install Visual Studio x64 C++ build tools + Windows SDK on the build machine.')
    # Metacharacters are not permitted in the transient cmd script's paths.
    if any(c in str(p) for p in [vc, HERE, tmp] for c in '\r\n%&|!^<>"'):
        raise ValueError('Use a simple trusted build directory')
    exe = tmp/name
    bat = tmp/'compile.cmd'
    bat.write_text(f'@call "{vc}" >nul\n@if errorlevel 1 exit /b 1\n@cl /nologo /utf-8 /std:c++17 /W4 /WX /MT /O2 /EHsc /GS /guard:cf /DUNICODE /D_UNICODE "{HERE/source}" /Fe:"{exe}" /link /DYNAMICBASE /NXCOMPAT /HIGHENTROPYVA /guard:cf setupapi.lib advapi32.lib shell32.lib ole32.lib wintrust.lib\n')
    subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/cmd.exe'),'/d','/c',str(bat)],cwd=tmp,check=True)
    return exe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iscc',type=Path,default=ISCC)
    parser.add_argument('--test-policy',action='store_true')
    parser.add_argument('--probe-current',action='store_true',help='Run the native device inspection without installing anything')
    parser.add_argument('--native-only',action='store_true')
    args = parser.parse_args()
    SCRATCH.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='build-',dir=SCRATCH,ignore_cleanup_errors=True) as d:
        tmp=Path(d)
        if args.test_policy:
            subprocess.run([compile_native(tmp,'policy_test.cpp','PolicyTest.exe')],check=True,cwd=tmp)
            return
        if args.probe_current:
            subprocess.run([compile_native(tmp,'probe_test.cpp','ReadbackOnly.exe')],check=True,cwd=tmp,timeout=30)
            return
        broker=compile_native(tmp,'driver.cpp','NearFarInstall.exe')
        if args.native_only: return
        if not (ROOT/'dist/NearFar/NearFar.exe').is_file() or not (ROOT/'dist/NearFar/_internal').is_dir():
            raise SystemExit('Build dist/NearFar/NearFar.exe (and _internal) first.')
        args.iscc=args.iscc.resolve(strict=True)
        subprocess.run([args.iscc,'/Qp','/DBroker='+str(broker),str(HERE/'NearFar.iss')],cwd=ROOT,check=True)
        setup=ROOT/'release/NearFar-Setup-0.1.7.exe'
        print(str(setup),setup.stat().st_size,'bytes; SHA-256',sha(setup))


if __name__=='__main__':
    main()
