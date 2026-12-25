"""Build the NearFar Windows app payload; the Setup compiler wraps this folder."""
from importlib import metadata
from pathlib import Path
import shutil
import struct
import sys

ROOT = Path(__file__).resolve().parent
APP_NAME = 'NearFar'


def pyinstaller_options():
    return [
        str(ROOT / 'main.py'), '--noconfirm', '--clean', '--windowed', '--onedir',
        '--name', APP_NAME, '--icon', str(ROOT / 'assets' / 'app.ico'),
        '--version-file', str(ROOT / 'packaging' / 'NearFar.version.txt'),
        '--add-data', str(ROOT / 'assets' / 'app.ico') + ';assets',
        '--add-data', str(ROOT / 'assets' / 'app.png') + ';assets',
        '--distpath', str(ROOT / 'dist'), '--workpath', str(ROOT / '.build'),
        '--specpath', str(ROOT / '.build'),
        '--hidden-import', 'ui', '--hidden-import', 'tray',
        '--hidden-import', 'controller', '--hidden-import', 'display_backend',
        '--hidden-import', 'native_types', '--hidden-import', 'i18n',
    ]


def copy_runtime_notices(destination):
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(sys.base_prefix) / 'LICENSE.txt', destination / 'Python-LICENSE.txt')
    shutil.copyfile(ROOT / 'LICENSE', destination / 'NearFar-LICENSE.txt')
    package = metadata.distribution('pyinstaller')
    notice = next(p for p in (package.files or ()) if p.name == 'COPYING.txt')
    (destination / 'PyInstaller-COPYING.txt').write_bytes(package.locate_file(notice).read_bytes())
    for text in (ROOT / 'packaging' / 'notices').glob('*.txt'):
        shutil.copyfile(text, destination / text.name)


def build():
    if sys.platform != 'win32' or struct.calcsize('P') != 8:
        raise RuntimeError('Build NearFar using 64-bit Windows Python.')
    import PyInstaller.__main__
    PyInstaller.__main__.run(pyinstaller_options())
    target = ROOT / 'dist' / APP_NAME
    copy_runtime_notices(target / 'licenses')
    shutil.copyfile(ROOT / 'packaging' / 'Readme-NearFar.txt', target / 'Readme-NearFar.txt')
    return target / (APP_NAME + '.exe')


if __name__ == '__main__':
    print(build())
