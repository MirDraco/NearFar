"""Transactional mode selection and visible selected-mode maintenance."""
import copy
import json
import math
import os
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

MODES = ('home', 'remote')
REMOTE_CHECK_INTERVAL = 5.0
RUN_PATH = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_NAME = 'NearFar'
PREVIOUS_RUN_NAME = 'MirDisplaySwitch'  # Compatibility for entries targeting this EXE only.
REFRESH_DROP_MESSAGE = ('주사율이 저장된 배치보다 낮아졌어요. 저장된 주사율은 그대로 두었어요. '
                        '현재 값을 쓰려면 배치를 직접 저장해 주세요.')


def refresh_drops(saved, current):
    """Monitors now slower than saved. A changed monitor set is a new layout, not a drop."""
    def rates(profile):
        return {o['monitor_path'].casefold(): o['actual']['hz'] for o in (profile or {}).get('outputs', [])}
    old, new = rates(saved), rates(current)
    if set(old) != set(new):
        return []
    return [{'saved_hz': old[key], 'actual_hz': new[key]} for key in old if new[key] < old[key] - 0.5]


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('x', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return copy.deepcopy(default)
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError('설정 파일이 너무 큽니다: ' + path.name)
    return json.loads(path.read_text(encoding='utf-8'))


class OperationLockBusy(RuntimeError):
    pass


@contextmanager
def data_lock(folder, *, timeout=15):
    """Cross-process lock shared by the GUI and its independent rollback child."""
    import msvcrt
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / 'operation.lock').open('a+b') as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        deadline = time.monotonic() + timeout
        while True:
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise OperationLockBusy('다른 화면 전환이 진행 중입니다. 잠시 후 다시 시도해 주세요.')
                time.sleep(0.05)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


class Controller:
    def __init__(self, backend, data_dir, *, clock=time.time, monotonic=time.monotonic,
                 spawn_watchdog=None, start_worker=True, timeout=30, launcher=None):
        self.backend = backend
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._clock = clock
        self._monotonic = monotonic
        self.timeout = timeout
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._spawn_watchdog = spawn_watchdog or self._start_watchdog
        self._launcher = launcher
        self._busy = False
        self._error = None
        self._message = '모드를 선택해 주세요. 첫 실행에서는 화면을 바꾸지 않아요.'
        self._drift_since = None
        self._last_retry = -1e9
        self._failures = 0
        self._conflict_times = []
        self._guard_state = '꺼짐'
        self._actual = None
        self._status_error = None
        self._next_remote_check = 0
        self._remote_valid = False
        self._remote_error = None
        with data_lock(self.data_dir):
            profiles = read_json(self.data_dir / 'profiles.json', {})
            if not isinstance(profiles, dict):
                raise ValueError('화면 프로필 형식이 잘못되었습니다.')
            self.profiles = profiles
            state = read_json(self.data_dir / 'state.json', {})
            if not isinstance(state, dict):
                raise ValueError('선택 모드 설정 형식이 잘못되었습니다.')
            self._selected = state.get('selected_mode') if state.get('selected_mode') in MODES else None
            self._guard = state.get('guard_enabled') is True and self._selected in self.profiles
            self._pending = read_json(self.data_dir / 'transaction.json')
            if not isinstance(self._pending, dict) or self._pending.get('phase') not in ('switching', 'pending'):
                self._pending = None
            self._startup = self._startup_is_enabled()
            try:
                actual = self._read_status()
                actual_mode = actual.get('mode')
                if actual_mode in MODES and not self._pending:
                    if actual_mode == 'home' and actual_mode not in self.profiles:
                        self.profiles[actual_mode] = backend.capture_profile(actual_mode)
                        self._write_profiles()
                    if self._selected is None:
                        self._selected = actual_mode
                if not self._pending:
                    self._check_remote_locked(actual)
            except Exception as exc:
                if not self._status_error:
                    self._error = str(exc)
            if self._pending:
                self._message = '확인되지 않은 전환을 복구 중이에요.'
                # An earlier watchdog may still be alive. Shared file locking prevents double rollback.
                self._pending['deadline'] = min(self._pending.get('deadline', self._clock()), self._clock())
                atomic_json(self.data_dir / 'transaction.json', self._pending)
        self._publish_view()
        if start_worker:
            self._thread = threading.Thread(target=self._worker, name='display-mode-maintenance', daemon=True)
            self._thread.start()

    def _write_profiles(self):
        atomic_json(self.data_dir / 'profiles.json', self.profiles)

    def _check_remote_locked(self, actual):
        """Validate only; caller holds the cross-process operation lock."""
        try:
            if not actual.get('vdd_available', True):
                self._remote_valid = False
                self._remote_error = None
                return
            profiles = read_json(self.data_dir / 'profiles.json', {})
            if not isinstance(profiles, dict):
                raise ValueError('화면 프로필 형식이 잘못되었습니다.')
            self.profiles = profiles
            if 'remote' in profiles:
                self.backend.validate_profile(profiles['remote'])
            else:
                if actual.get('mode') == 'remote':
                    profile = self.backend.capture_profile('remote')
                    self.backend.validate_profile(profile)
                else:
                    # The native default builder already runs SDC_VALIDATE, never SDC_APPLY.
                    profile = self.backend.default_remote_profile()
                profiles = dict(profiles, remote=profile)
                atomic_json(self.data_dir / 'profiles.json', profiles)
                self.profiles = profiles
            self._remote_valid = True
            self._remote_error = None
        except Exception as exc:
            self._remote_valid = False
            self._remote_error = str(exc)
        finally:
            self._next_remote_check = self._monotonic() + REMOTE_CHECK_INTERVAL

    def _refresh_remote(self, actual):
        """Skip contested checks; the transaction gets priority over readiness."""
        self._next_remote_check = self._monotonic() + REMOTE_CHECK_INTERVAL
        try:
            with data_lock(self.data_dir, timeout=0):
                journal = read_json(self.data_dir / 'transaction.json')
                if isinstance(journal, dict) and journal.get('phase') in ('switching', 'pending'):
                    return False
                self._check_remote_locked(actual)
        except OperationLockBusy:
            return False
        return True

    def _write_state(self):
        atomic_json(self.data_dir / 'state.json', {'version': 1, 'selected_mode': self._selected, 'guard_enabled': self._guard})

    def _log(self, event, **details):
        folder = self.data_dir / 'logs'
        folder.mkdir(exist_ok=True)
        path = folder / 'events.jsonl'
        if path.exists() and path.stat().st_size > 1024 * 1024:
            os.replace(path, folder / 'events.previous.jsonl')
        with path.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'time': time.time(), 'event': event, **details}, ensure_ascii=False) + '\n')

    def _start_watchdog(self, transaction):
        args = [sys.executable]
        if not getattr(sys, 'frozen', False):
            args.append(str(Path(__file__).with_name('main.py')))
        args += ['--watchdog', str(self.data_dir), transaction['id']]
        child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), close_fds=True)
        ready = self.data_dir / ('watchdog-' + transaction['id'] + '.ready')
        for _ in range(100):
            if ready.exists():
                return child
            if child.poll() is not None:
                break
            time.sleep(0.05)
        child.terminate()
        raise RuntimeError('독립 자동 복구 프로세스의 준비를 확인하지 못했습니다. 화면은 바꾸지 않았어요.')

    def _read_status(self):
        try:
            actual = self.backend.status()
        except Exception as exc:
            self._actual = None
            self._status_error = str(exc)
            self._remote_valid = False
            self._remote_error = None
            raise
        self._actual = actual
        self._status_error = None
        if not actual.get('vdd_available', True):
            self._remote_valid = False
            self._remote_error = None
        return actual

    @contextmanager
    def _update_view(self):
        with self._lock:
            try:
                yield
            finally:
                self._publish_view()

    def _publish_view(self):
        # Publish a replacement snapshot; Tk never waits on native work or the journal.
        self._snapshot = {
            'selected_mode': self._selected, 'actual': self._actual, 'busy': self._busy,
            'pending': self._pending is not None,
            'deadline': self._pending['deadline'] if self._pending else None,
            'guard_enabled': self._guard, 'guard_state': self._guard_state,
            'error': self._status_error or self._error, 'message': self._message,
            'home_saved': 'home' in self.profiles, 'remote_saved': 'remote' in self.profiles,
            'remote_ready': bool(self._remote_valid and 'remote' in self.profiles
                                 and (self._actual or {}).get('vdd_available')),
            'remote_error': self._remote_error, 'startup_enabled': self._startup,
        }

    def view(self):
        view = copy.deepcopy(self._snapshot)
        deadline = view.pop('deadline')
        view['seconds_left'] = max(0, math.ceil(deadline - self._clock())) if deadline is not None else 0
        return view

    def _sync_journal(self):
        if self._pending is None:
            return
        saved = read_json(self.data_dir / 'transaction.json')
        if not isinstance(saved, dict) or saved.get('id') != self._pending.get('id'):
            return
        if saved.get('phase') in ('rolled_back', 'confirmed'):
            state = read_json(self.data_dir / 'state.json', {})
            self._selected = state.get('selected_mode', self._selected)
            self._guard = state.get('guard_enabled') is True
            self._pending = None
            self._message = '이전 화면으로 복구했어요.' if saved['phase'] == 'rolled_back' else '선택한 모드를 유지해요.'

    def switch(self, mode, *, _recover=False):
        if mode not in MODES:
            raise ValueError('알 수 없는 화면 모드입니다.')
        with self._update_view(), data_lock(self.data_dir):
            self._sync_journal()
            if self._pending or self._busy:
                raise RuntimeError('진행 중인 전환을 먼저 확인하거나 취소해 주세요.')
            self._busy = True
            self._error = None
            self._publish_view()
            transaction = None
            try:
                actual = self._read_status()
                before = actual.get('mode')
                if before not in MODES:
                    if not _recover or mode != 'home' or 'home' not in self.profiles:
                        raise RuntimeError('혼합 화면 상태예요. 저장된 집 배치가 있으면 물리 화면 복구를 누르거나 Windows 디스플레이 설정을 열어 주세요.')
                    # Explicit physical recovery chooses the saved home as its safe fallback;
                    # never persist or guess a mixed/unknown topology as a new named profile.
                    before = 'home'
                    previous = copy.deepcopy(self.profiles['home'])
                else:
                    previous = self.backend.capture_profile(before)
                    # Roll back to the real prior layout, but never let a refresh drop
                    # caused by another app replace the saved one.
                    if not refresh_drops(self.profiles.get(before), previous):
                        self.profiles[before] = previous
                if mode not in self.profiles:
                    if mode == 'remote':
                        self.profiles[mode] = self.backend.default_remote_profile()
                    else:
                        raise RuntimeError('집 화면 배치가 저장되지 않았어요. 먼저 물리 모니터를 켜고 배치를 저장해 주세요.')
                target = copy.deepcopy(self.profiles[mode])
                self.backend.validate_profile(target)
                self._write_profiles()
                transaction = {'version': 1, 'id': uuid.uuid4().hex, 'phase': 'switching', 'deadline': self._clock() + self.timeout,
                               'target_mode': mode, 'previous_mode': before, 'previous_selected': before,
                               'previous_guard': self._guard, 'previous_profile': previous, 'target_profile': target}
                atomic_json(self.data_dir / 'transaction.json', transaction)
                self._spawn_watchdog(transaction)
                self._pending = transaction
                actual = self._apply_and_read_status(target)
                if not self.backend.matches_profile(target, actual):
                    raise RuntimeError('Windows의 실제 출력이 요청한 프로필과 다릅니다.')
                transaction['phase'] = 'pending'
                # Set the deadline after native mode settling, while the watchdog was armed before APPLY.
                transaction['deadline'] = self._clock() + self.timeout
                atomic_json(self.data_dir / 'transaction.json', transaction)
                self._message = '화면이 보이면 유지해 주세요. 확인하지 않으면 자동 복구돼요.'
                self._log('switch_pending', mode=mode)
            except Exception as exc:
                self._error = str(exc)
                if transaction is not None and self._pending is not None:
                    try:
                        self._rollback_locked(transaction)
                    except Exception as rollback_exc:
                        self._error += ' / 복구 확인 필요: ' + str(rollback_exc)
                elif transaction is not None:
                    transaction['phase'] = 'aborted'
                    atomic_json(self.data_dir / 'transaction.json', transaction)
                raise
            finally:
                self._busy = False
        return self.view()

    def confirm(self):
        with self._update_view(), data_lock(self.data_dir):
            self._sync_journal()
            if not self._pending:
                raise RuntimeError('확인할 전환이 없습니다.')
            if self._clock() >= self._pending['deadline']:
                self._rollback_locked(self._pending)
                raise RuntimeError('확인 시간이 지나 이전 화면으로 복구했어요.')
            if not self.backend.matches_profile(self._pending['target_profile'], self._read_status()):
                raise RuntimeError('화면 구성이 달라졌어요. 취소하거나 다시 전환해 주세요.')
            self._selected = self._pending['target_mode']
            self._guard = True
            self._guard_state = '선택한 모드 유지 중'
            self._write_state()
            self._pending['phase'] = 'confirmed'
            atomic_json(self.data_dir / 'transaction.json', self._pending)
            self._pending = None
            self._drift_since = None
            self._failures = 0
            self._message = '선택한 모드를 유지해요. 파섹이 구성을 바꾸면 이 모드로 복원해요.'
            self._error = None
            self._log('mode_confirmed', mode=self._selected)
        return self.view()

    def _rollback_locked(self, transaction):
        actual = self._apply_and_read_status(transaction['previous_profile'])
        if not self.backend.matches_profile(transaction['previous_profile'], actual):
            raise RuntimeError('이전 화면 복구 결과를 확인하지 못했어요.')
        self._selected = transaction.get('previous_selected') or transaction['previous_mode']
        self._guard = transaction.get('previous_guard') is True
        self._write_state()
        transaction['phase'] = 'rolled_back'
        atomic_json(self.data_dir / 'transaction.json', transaction)
        self._pending = None
        self._message = '이전 화면으로 복구했어요.'
        self._log('rollback', mode=transaction['previous_mode'])

    def cancel(self):
        with self._update_view(), data_lock(self.data_dir):
            self._sync_journal()
            if self._pending:
                self._rollback_locked(self._pending)
        return self.view()

    def _apply_and_read_status(self, profile):
        busy = self._busy
        self._busy = True
        self._publish_view()
        try:
            self.backend.apply_profile(profile)
            return self._read_status()
        except Exception:
            self._actual = None  # An unsuccessful apply can still have changed the outputs.
            self._remote_valid = False
            raise
        finally:
            self._busy = busy

    def tick(self):
        with self._update_view():
            self._sync_journal()
            if self._busy:
                return
            if self._pending:
                if self._clock() >= self._pending['deadline']:
                    with data_lock(self.data_dir):
                        self._sync_journal()
                        if self._pending:
                            self._rollback_locked(self._pending)
                        else:
                            self._read_status()
                else:
                    self._read_status()
                return
            actual = self._read_status()
            if actual.get('vdd_available', True) and self._monotonic() >= self._next_remote_check:
                if not self._refresh_remote(actual):
                    return
            selected = self._selected
            if not self._guard or selected is None or selected not in self.profiles:
                self._guard_state = '꺼짐'
                return
            expected = self.profiles[selected]
            now = self._clock()
            self._conflict_times = [stamp for stamp in self._conflict_times if now - stamp < 60]
            if self.backend.matches_profile(expected, actual):
                self._drift_since = None
                self._failures = 0
                self._guard_state = '선택한 모드 유지 중'
                if self._message == REFRESH_DROP_MESSAGE:
                    self._message = '선택한 모드를 유지해요.'
                return
            if actual.get('mode') == selected:
                # User adjusted their layout, not a mode handoff. Keep the adjustment, never fight it.
                current = self.backend.capture_profile(selected)
                self._drift_since = None
                drops = refresh_drops(expected, current)
                if drops:
                    # Windows or a remote app can lower the rate; only an explicit save accepts that.
                    if self._message != REFRESH_DROP_MESSAGE:
                        self._log('refresh_drop_not_saved', mode=selected, outputs=drops)
                    self._message = REFRESH_DROP_MESSAGE
                    self._guard_state = '주사율 변경 감지'
                    return
                self.profiles[selected] = current
                self._write_profiles()
                self._guard_state = '새 배치를 저장했어요'
                self._log('layout_updated', mode=self._selected)
                return
            privacy_drift = self._selected == 'remote' and any(out.get('kind') == 'physical' for out in actual.get('outputs', []))
            if self._drift_since is None:
                self._drift_since = now
                self._guard_state = '다른 프로그램의 화면 변경 확인 중'
                if not privacy_drift:
                    return
            if (not privacy_drift and now - self._drift_since < 2) or now - self._last_retry < min(60, 3 * (2 ** self._failures)):
                return
            if self._failures >= 3 or len(self._conflict_times) >= 3:
                self._guard = False
                self._guard_state = '반복 충돌로 일시 중지'
                self._error = '다른 프로그램이 화면을 반복 변경해 모드 유지를 멈췄어요. 오류 기록을 확인해 주세요.'
                self._write_state()
                return
            self._last_retry = now
            try:
                with data_lock(self.data_dir):
                    if not self.backend.matches_profile(expected, self._apply_and_read_status(expected)):
                        raise RuntimeError('선택 모드 재적용 결과가 다릅니다.')
                self._guard_state = '선택 모드로 되돌렸어요'
                self._message = '다른 프로그램의 화면 변경을 감지해 선택 모드로 되돌렸어요.'
                self._log('guard_reapplied', mode=self._selected)
                self._drift_since = None
                self._failures = 0
                self._conflict_times.append(now)
            except Exception as exc:
                self._failures += 1
                self._error = str(exc)
                self._guard_state = '재적용 대기 — ' + str(self._failures) + '/3'
                self._log('guard_failed', mode=self._selected, error=str(exc))

    def _worker(self):
        while not self._stop.wait(0.5):
            try:
                self.tick()
            except Exception as exc:
                with self._update_view():
                    if not self._status_error:
                        self._error = str(exc)
                    self._guard_state = '잠금 화면 또는 장치 접근 대기'

    def save_current(self):
        with self._update_view(), data_lock(self.data_dir):
            if self._pending:
                raise RuntimeError('전환을 확인한 다음 저장해 주세요.')
            mode = self._read_status().get('mode')
            if mode not in MODES:
                raise RuntimeError('집 또는 원격 모드의 완전한 배치만 저장할 수 있어요.')
            self.profiles[mode] = self.backend.capture_profile(mode)
            self._write_profiles()
            self._message = '현재 화면 배치를 저장했어요.'
            self._error = None
        return self.view()

    def set_guard(self, enabled):
        with self._update_view():
            if self._pending:
                raise RuntimeError('전환을 먼저 확인하거나 취소해 주세요.')
            if enabled and self._selected not in self.profiles:
                raise RuntimeError('저장된 선택 모드가 없어요.')
            self._guard = bool(enabled)
            self._failures = 0
            self._drift_since = None
            self._write_state()
        return self.view()

    def recover_home(self):
        return self.switch('home', _recover=True)

    def open_display_settings(self):
        os.startfile('ms-settings:display')

    def open_logs(self):
        folder = self.data_dir / 'logs'
        folder.mkdir(exist_ok=True)
        os.startfile(str(folder))

    def _owns_startup(self, key, name):
        import winreg
        if not self._launcher:
            return False
        try:
            value, kind = winreg.QueryValueEx(key, name)
            path = str(self._launcher)
            commands = (subprocess.list2cmdline([path, '--tray']), f'"{path}" --tray')
            return kind == winreg.REG_SZ and isinstance(value, str) and value.casefold() in (c.casefold() for c in commands)
        except FileNotFoundError:
            return False

    def _startup_is_enabled(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_PATH) as key:
                return any(self._owns_startup(key, name) for name in (RUN_NAME, PREVIOUS_RUN_NAME))
        except OSError:
            return False

    def set_startup(self, enabled):
        import winreg
        if not self._launcher:
            raise RuntimeError('설치된 실행 파일 경로가 없어 자동 시작을 설정할 수 없어요.')
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_PATH, 0, winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ,
                                 subprocess.list2cmdline([str(self._launcher), '--tray']))
            for name in ((PREVIOUS_RUN_NAME,) if enabled else (RUN_NAME, PREVIOUS_RUN_NAME)):
                try:
                    if self._owns_startup(key, name):
                        winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
        with self._update_view():
            self._startup = self._startup_is_enabled()
        return self.view()

    def close(self):
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=0.2)
        if not self._lock.acquire(timeout=0.2):
            # The independently armed watchdog owns rollback if an operation is stuck.
            return
        try:
            # Do not rewrite a snapshot without the operation lock. The independently
            # armed watchdog will roll back at the existing deadline if still pending.
            self._guard_state = '앱 종료 — 모드 유지 중지'
            self._publish_view()
        finally:
            self._lock.release()


def rollback_watchdog(backend, data_dir, transaction_id):
    """Child process survives GUI crash; never switches a confirmed transaction."""
    folder = Path(data_dir)
    path = folder / 'transaction.json'
    (folder / ('watchdog-' + transaction_id + '.ready')).write_text('ready', encoding='ascii')
    failures = 0
    while True:
        try:
            transaction = read_json(path)
            if not isinstance(transaction, dict) or transaction.get('id') != transaction_id:
                return
            if transaction.get('phase') not in ('switching', 'pending'):
                return
            if time.time() < transaction.get('deadline', 0):
                time.sleep(0.2)
                continue
            with data_lock(folder):
                transaction = read_json(path)
                if not isinstance(transaction, dict) or transaction.get('id') != transaction_id or transaction.get('phase') not in ('switching', 'pending'):
                    return
                if time.time() < transaction.get('deadline', 0):
                    continue
                backend.apply_profile(transaction['previous_profile'])
                if not backend.matches_profile(transaction['previous_profile'], backend.status()):
                    raise RuntimeError('독립 복구 결과를 확인하지 못했습니다.')
                atomic_json(folder / 'state.json', {'version': 1, 'selected_mode': transaction.get('previous_selected') or transaction['previous_mode'],
                                                   'guard_enabled': transaction.get('previous_guard') is True})
                transaction['phase'] = 'rolled_back'
                atomic_json(path, transaction)
                return
        except Exception as exc:
            # Lock/desktop access can temporarily fail during remote/session transitions.
            # Stay alive and recheck ID + phase on every retry, never resurrect confirmation.
            failures += 1
            try:
                logs = folder / 'logs'
                logs.mkdir(exist_ok=True)
                with (logs / 'rollback-error.log').open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps({'time': time.time(), 'transaction': transaction_id, 'attempt': failures, 'error': str(exc)}, ensure_ascii=False) + '\n')
            except OSError:
                pass
            time.sleep(min(30, 0.5 * (2 ** min(failures - 1, 6))))
