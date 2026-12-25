"""NearFar — native Windows GUI and independent rollback entry."""
import argparse
from contextlib import nullcontext
import ctypes
from ctypes import wintypes
import json
import os
import stat
import sys
from pathlib import Path


_PREFERENCE_FILES = ('profiles.json', 'state.json', 'language.json')
_COMPLETED_PHASES = ('confirmed', 'rolled_back', 'aborted')
_JOURNAL_LIMIT = 4 * 1024 * 1024  # Match the controller's limit.


def arguments(argv=None):
    parser = argparse.ArgumentParser(description='NearFar — switch your local and virtual displays')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--tray', action='store_true', help='start in the notification area')
    action.add_argument('--status', action='store_true', help='read the active display layout')
    action.add_argument('--initialize', action='store_true', help='save missing profiles without switching')
    action.add_argument('--validate', choices=('home', 'remote'), help='validate a profile without switching')
    action.add_argument('--watchdog', nargs=2, metavar=('DATA_DIR', 'TRANSACTION_ID'), help=argparse.SUPPRESS)
    action.add_argument('--check-ui', action='store_true', help=argparse.SUPPRESS)
    action.add_argument('--check-driver-display', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--data-dir', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--smoke-seconds', type=int, default=0, help=argparse.SUPPRESS)
    return parser.parse_args(argv)


class DataDirectoryConflict(RuntimeError):
    """No safe default directory could be selected for recovery."""


def _possibly_present(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        pass  # An inaccessible record must not be treated as absent.
    return True


def _journal_state(path):
    """Return (present, needs attention); only known terminal phases are settled."""
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False, False
    except OSError:
        return True, True
    if not stat.S_ISREG(mode):
        return True, True
    try:
        with path.open('rb') as stream:
            raw = stream.read(_JOURNAL_LIMIT + 1)
        if len(raw) > _JOURNAL_LIMIT:
            return True, True
        journal = json.loads(raw.decode('utf-8'))
    except (OSError, ValueError, RecursionError):
        return True, True
    return True, not isinstance(journal, dict) or journal.get('phase') not in _COMPLETED_PHASES


def _directory_state(folder):
    from driver_setup import SNAPSHOT

    journal = folder / 'transaction.json'
    has_journal, unresolved = _journal_state(journal)
    snapshot = folder / SNAPSHOT
    recovery = [journal] if unresolved else []
    if _possibly_present(snapshot):
        recovery.append(snapshot)  # Left by an older Setup; never discard it silently.
    # An empty folder, log, or lock is not saved user state.
    populated = bool(recovery) or has_journal or any(_possibly_present(folder / name) for name in _PREFERENCE_FILES)
    return populated, recovery


def default_data_dir():
    local = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local')))
    current, previous = local / 'NearFar', local / 'MirDisplaySwitch'
    current_populated, current_recovery = _directory_state(current)
    previous_populated, previous_recovery = _directory_state(previous)
    if current_recovery and previous_recovery:
        records = '\n'.join(str(path) for path in current_recovery + previous_recovery)
        raise DataDirectoryConflict(
            'Both NearFar and MirDisplaySwitch may need recovery:\n' + records +
            '\nClose NearFar and Setup, back up both folders, and resolve the listed recovery records '
            'before retrying. Do not delete the records to bypass this check.'
        )
    if previous_recovery or (not current_populated and previous_populated):
        return previous
    return current


def error_log_dir(args):
    if not isinstance(args, argparse.Namespace):
        args = arguments(args)
    data_dir = getattr(args, 'resolved_data_dir', None) or args.data_dir
    return data_dir / 'logs' if data_dir is not None else None


def report_startup_error(error, args):
    import traceback

    read_only = args.status or args.validate or args.check_ui or args.check_driver_display
    data_dir = getattr(args, 'resolved_data_dir', None)
    folder = None if read_only or data_dir is None else error_log_dir(args)
    log_path = None
    if folder is not None:
        try:
            # Do not re-create the selected data directory if it has disappeared.
            folder.mkdir(exist_ok=True)
            with (folder / 'startup-error.log').open('a', encoding='utf-8') as stream:
                traceback.print_exception(error, file=stream)
            log_path = folder
        except OSError:
            pass  # Report the original error even when logging fails.
    if sys.stderr is not None:
        traceback.print_exception(error, file=sys.stderr)
    elif not (read_only or args.initialize or args.watchdog):
        from i18n import LanguagePreference
        korean = LanguagePreference(data_dir).language == 'ko'
        label = '오류 기록:' if korean else 'Error log:'
        title = 'NearFar — 확인 필요' if korean else 'NearFar — startup error'
        details = f'\n\n{label} {log_path}' if log_path is not None else ''
        ctypes.windll.user32.MessageBoxW(None, f'{error}{details}', title, 0x10)


def setup_in_progress():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenMutexW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.OpenMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenMutexW(0x100000, False, 'Global\\NearFar.Setup.47E34C81')
    if handle:
        kernel.CloseHandle(handle)
        return True
    # A mutex with a restrictive ACL still means an installer is active.
    return ctypes.get_last_error() != 2


def set_dpi_awareness():
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass


class SingleInstance:
    def __init__(self):
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        kernel.CreateMutexW.restype = ctypes.c_void_p
        self.kernel = kernel
        self.handle = kernel.CreateMutexW(None, False, 'Local\\MirDisplaySwitch.Interactive')
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.already_exists = ctypes.get_last_error() == 183

    def close(self):
        if self.handle:
            self.kernel.CloseHandle.argtypes = [ctypes.c_void_p]
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def request_existing_window():
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    user.FindWindowW.restype = ctypes.c_void_p
    hwnd = user.FindWindowW(None, 'NearFar')
    if hwnd:
        user.ShowWindowAsync(ctypes.c_void_p(hwnd), 9)
        user.SetForegroundWindow(ctypes.c_void_p(hwnd))
        return True
    return False


def asset_folder():
    return Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'assets'


def check_ui_resources():
    """Exercise the packaged widget toolkit without touching display state or the tray."""
    import tkinter as tk
    import ui
    import tray
    from i18n import LanguagePreference

    root = tk.Tk()
    try:
        root.withdraw()
        root.iconbitmap(str(asset_folder() / 'app.ico'))
        image = tk.PhotoImage(master=root, file=str(asset_folder() / 'app.png'))
        if image.width() < 16 or image.height() < 16:
            raise RuntimeError('Invalid app icon resource')
        if not callable(ui.run_ui) or not callable(tray.NativeTray):
            raise RuntimeError('The app UI could not be loaded')
        LanguagePreference()
        root.update_idletasks()
    finally:
        root.destroy()
    return 0


def main(argv=None):
    return _run(arguments(argv))


def _run(args):
    set_dpi_awareness()
    if args.check_ui:
        return check_ui_resources()
    interactive = not (args.status or args.initialize or args.validate or args.watchdog or
                       args.check_driver_display)
    if interactive and setup_in_progress():
        raise RuntimeError('NearFar Setup is running. Close Setup before opening NearFar.\n설치를 마친 뒤 NearFar를 열어 주세요.')
    from display_backend import DisplayBackend
    from controller import Controller, rollback_watchdog
    backend = DisplayBackend()
    if args.check_driver_display:
        from driver_setup import MultipleVirtualDisplays, check_driver_display
        try:
            check_driver_display(backend)
        except MultipleVirtualDisplays:
            return 3  # Setup explains this case separately.
        return 0
    if args.watchdog:
        folder, transaction = args.watchdog
        # Only operate in the supplied owner's dedicated data directory; no arbitrary profile path.
        folder = Path(folder).resolve()
        if not folder.is_dir() or len(transaction) != 32 or any(c not in '0123456789abcdef' for c in transaction):
            raise ValueError('Invalid rollback transaction')
        rollback_watchdog(backend, folder, transaction)
        return 0
    if args.status:
        print(json.dumps(backend.status(), ensure_ascii=False, indent=2))
        return 0
    folder = args.resolved_data_dir = args.data_dir or default_data_dir()
    if args.initialize or args.validate:
        from controller import read_json, atomic_json, data_lock
        # Serialize profile writes with recovery, but never create a lock for
        # validation: it only reads atomically published files and cannot APPLY.
        with data_lock(folder) if args.initialize else nullcontext():
            journal = read_json(folder / 'transaction.json', {})
            if isinstance(journal, dict) and journal.get('phase') in ('switching', 'pending'):
                raise RuntimeError('확인되지 않은 화면 전환이 있어요. 앱에서 먼저 유지 또는 복구해 주세요.')
            profiles = read_json(folder / 'profiles.json', {})
            if not isinstance(profiles, dict):
                raise ValueError('화면 프로필 형식이 잘못되었습니다.')
            actual = backend.status()
            mode = actual.get('mode')
            if mode in ('home', 'remote') and mode not in profiles:
                profiles[mode] = backend.capture_profile(mode)
            if 'remote' not in profiles and actual.get('vdd_available', True):
                profiles['remote'] = backend.default_remote_profile()
            if args.initialize:
                atomic_json(folder / 'profiles.json', profiles)
                result = {'initialized': True, 'actual': actual, 'home_saved': 'home' in profiles, 'remote_saved': 'remote' in profiles}
            else:
                if args.validate not in profiles:
                    raise RuntimeError('해당 모드의 화면 프로필이 없습니다.')
                result = backend.validate_profile(profiles[args.validate])
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    instance = SingleInstance()
    if instance.already_exists:
        request_existing_window()
        instance.close()
        return 0
    try:
        if setup_in_progress():
            raise RuntimeError('NearFar Setup is running. Close Setup before opening NearFar.\n설치를 마친 뒤 NearFar를 열어 주세요.')
        ctl = Controller(backend, folder, launcher=Path(sys.executable) if getattr(sys, 'frozen', False) else None)
        from ui import run_ui
        icon = asset_folder() / 'app.ico'
        def ready(root):
            if args.smoke_seconds:
                root.after(max(1, args.smoke_seconds) * 1000, root.destroy)
        try:
            return run_ui(ctl, start_hidden=args.tray, icon_path=icon, on_ready=ready)
        finally:
            ctl.close()
    finally:
        instance.close()


if __name__ == '__main__':
    args = arguments()
    try:
        raise SystemExit(_run(args))
    except Exception as error:
        report_startup_error(error, args)
        raise SystemExit(1)
