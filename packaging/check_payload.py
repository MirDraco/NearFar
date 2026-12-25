"""Read-only native checks and packaged runtime smoke. No display APPLY."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.build' / 'check'


def frozen_checks(data_dir, *, has_saved_profiles):
    actions = [['--check-ui'], ['--status']]
    if has_saved_profiles:
        actions.extend([['--initialize'], ['--validate', 'home'], ['--validate', 'remote']])
    return [action + ['--data-dir', str(data_dir)] for action in actions]


def check(exe, saved_profiles=None):
    if exe.name != 'NearFar.exe' or not exe.is_file():
        raise ValueError('Pass the built NearFar.exe with its payload folder intact.')
    from display_backend import DisplayBackend
    backend = DisplayBackend()
    before = backend.status()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    reports = []
    with tempfile.TemporaryDirectory(prefix='check-', dir=SCRATCH) as name:
        data_dir = Path(name)
        has_saved = saved_profiles is not None
        if saved_profiles is not None:
            shutil.copyfile(saved_profiles, data_dir / 'profiles.json')
        for flags in frozen_checks(data_dir, has_saved_profiles=has_saved):
            result = subprocess.run([str(exe), *flags], timeout=25, check=False)
            reports.append({'action': flags[:-2], 'exit_code': result.returncode})
            if result.returncode:
                log = data_dir / 'logs' / 'startup-error.log'
                detail = log.read_text(encoding='utf-8')[-1500:] if log.is_file() else 'no startup log'
                raise RuntimeError(f'{reports[-1]}\n{detail}')
    after = backend.status()
    if before['fingerprint'] != after['fingerprint']:
        raise RuntimeError('The live display layout changed during read-only validation.')
    with exe.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'payload': str(exe), 'payload_sha256': digest,
            'native_mode': after['mode'], 'fingerprint_unchanged': True, 'checks': reports}


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=Path, nargs='?', default=ROOT / 'dist' / 'NearFar' / 'NearFar.exe')
    parser.add_argument('--saved-profiles', type=Path, help='Optional profiles.json to copy into a disposable test directory')
    args = parser.parse_args()
    print(json.dumps(check(args.exe.resolve(), args.saved_profiles), ensure_ascii=False, indent=2))
