"""Check what the compiler packed into Setup, and optionally the built app's GUI resources.
Does not run Setup, open the UI, touch the registry, or change drivers.

The manifest is written by the Inno compiler during the build. It proves which
source files were packed, not that a finished Setup file unpacks correctly.
"""
import argparse
import csv
import ctypes
import json
from pathlib import Path
import subprocess
from build import ROOT, HERE, sha

BROKER = 'nearfarinstall.exe'
FORBIDDEN = ('mttvdd', 'nefcon', '.inf', '.cat', 'vdd_settings')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--setup',default=ROOT/'release/NearFar-Setup-0.1.7.exe',type=Path)
    p.add_argument('--check-ui',action='store_true')
    a=p.parse_args()
    if ctypes.windll.shell32.IsUserAnAdmin():raise SystemExit('Run smoke as an ordinary user. No elevation.')
    setup=a.setup.resolve(strict=True)
    manifest=setup.with_suffix('.manifest.txt')
    if abs(setup.stat().st_mtime-manifest.stat().st_mtime)>120:raise SystemExit('Manifest and Setup are from different builds.')
    with manifest.open(encoding='utf-8-sig',newline='') as stream:
        rows=list(csv.DictReader(stream,delimiter='\t'))
    packed={}
    for row in rows:
        path=Path(row['SourceFilename'])
        packed[path.name.casefold() if path.name.casefold()==BROKER else str(path.resolve()).casefold()]=row['SHA256Sum'].casefold()
    bad=[name for name in packed if any(word in Path(name).name.casefold() for word in FORBIDDEN)]
    if bad:raise SystemExit(f'Driver files must not ship: {bad}')
    expected={str(f.resolve()).casefold():f for base in (ROOT/'dist/NearFar',HERE/'notices') for f in base.rglob('*') if f.is_file()}
    if set(packed)-set(expected)!={BROKER} or set(expected)-set(packed):
        raise SystemExit(f'Inventory mismatch: missing={set(expected)-set(packed)}, extra={set(packed)-set(expected)}')
    for key,source in expected.items():
        if sha(source)!=packed[key]:raise SystemExit('Packed data differs from source: '+key)
    if a.check_ui:
        app=ROOT/'dist/NearFar'
        subprocess.run([app/'NearFar.exe','--check-ui'],cwd=app,check=True,timeout=45)
    print(json.dumps({'setup':str(setup),'sha256':sha(setup),'bytes':setup.stat().st_size,'files_packed':len(packed),
                      'files_hash_matched':len(expected),'driver_files':0,'check_ui_exit':0 if a.check_ui else None},indent=2))


if __name__=='__main__':main()
