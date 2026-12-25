import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class FakeBackend:
    def __init__(self):
        self.mode = 'home'
        self.applied = []
        self.fail_mode = None
    def status(self):
        return {'mode': self.mode, 'outputs': [{'kind': 'physical' if self.mode == 'home' else 'mttvdd'}], 'fingerprint': self.mode}
    def capture_profile(self, mode):
        if self.mode != mode:
            raise ValueError('wrong mode')
        return {'mode': mode, 'profile_version': 1}
    def default_remote_profile(self):
        return {'mode': 'remote', 'profile_version': 1}
    def validate_profile(self, profile):
        if profile['mode'] == self.fail_mode:
            raise ValueError('unsupported mode')
        return {'valid': True}
    def apply_profile(self, profile):
        self.validate_profile(profile)
        self.mode = profile['mode']
        self.applied.append(self.mode)
        return self.status()
    def matches_profile(self, profile, status):
        return profile['mode'] == status['mode']

class Clock:
    now = 1000.0
    def __call__(self):
        return self.now

class ReadinessBackend(FakeBackend):
    def __init__(self, *, available=False, fail=False):
        super().__init__()
        self.available = available
        self.fail = fail
        self.validation_attempts = []

    def status(self):
        return dict(super().status(), vdd_available=self.available)

    def default_remote_profile(self):
        profile = super().default_remote_profile()
        self.validate_profile(profile)  # Native default builder already validates.
        return profile

    def validate_profile(self, profile):
        self.validation_attempts.append(profile)
        if self.fail:
            raise OSError('VDD temporarily not ready')
        return super().validate_profile(profile)


class ControllerTests(unittest.TestCase):
    def test_readiness_skips_contended_operation_lock_and_retries_later(self):
        from controller import Controller
        from unittest.mock import patch
        import msvcrt
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend, clock = ReadinessBackend(), Clock()
            ctl = Controller(backend, folder, clock=clock, monotonic=clock, start_worker=False)
            backend.available = True
            clock.now += 10
            with patch.object(msvcrt, 'locking', side_effect=OSError('held')) as lock, \
                 patch('controller.time.sleep', side_effect=AssertionError('readiness must not wait on the disk lock')):
                ctl.tick()
                ctl.tick()
                lock.assert_called_once()
            self.assertFalse(ctl.view()['remote_ready'])
            self.assertEqual(backend.validation_attempts, [])
            clock.now += 10
            ctl.tick()
            self.assertTrue(ctl.view()['remote_ready'])
            self.assertEqual(backend.applied, [])
            ctl.close()

    def test_failed_startup_validation_retries_at_bounded_cadence(self):
        from controller import Controller, read_json
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            data = Path(folder)
            backend, clock = ReadinessBackend(available=True, fail=True), Clock()
            ctl = Controller(backend, data, clock=clock, monotonic=clock, start_worker=False)
            initial = ctl.view()
            self.assertTrue(initial['actual']['vdd_available'])
            self.assertFalse(initial['remote_ready'])
            self.assertFalse(initial['remote_saved'])
            self.assertIn('temporarily not ready', initial['remote_error'])
            self.assertEqual(len(backend.validation_attempts), 1)
            for _ in range(4):
                clock.now += 0.5
                ctl.tick()
            self.assertEqual(len(backend.validation_attempts), 1)
            self.assertNotIn('remote', read_json(data / 'profiles.json', {}) or {})

            backend.fail = False
            clock.now += 10
            ctl.tick()
            self.assertTrue(ctl.view()['remote_ready'])
            self.assertIsNone(ctl.view()['remote_error'])
            self.assertEqual(len(backend.validation_attempts), 2)
            self.assertEqual(backend.applied, [])
            ctl.close()

    def test_readiness_retry_preserves_profile_saved_after_startup(self):
        from controller import Controller, atomic_json, read_json
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            data = Path(folder)
            backend, clock = ReadinessBackend(), Clock()
            ctl = Controller(backend, data, clock=clock, monotonic=clock, start_worker=False)
            saved = {'home': {'mode': 'home', 'custom': 'home'}, 'remote': {'mode': 'remote', 'custom': 'remote'}}
            path = data / 'profiles.json'
            atomic_json(path, saved)
            before = path.read_bytes()

            backend.available = True
            backend.fail = True
            clock.now += 10
            ctl.tick()
            self.assertTrue(ctl.view()['remote_saved'])
            self.assertFalse(ctl.view()['remote_ready'])
            self.assertEqual(path.read_bytes(), before)

            backend.fail = False
            clock.now += 10
            ctl.tick()
            self.assertTrue(ctl.view()['remote_ready'])
            self.assertEqual(backend.validation_attempts, [saved['remote'], saved['remote']])
            self.assertEqual(read_json(path), saved)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(backend.applied, [])
            ctl.close()

    def test_late_vdd_does_not_seed_profile_during_external_transaction(self):
        from controller import Controller, atomic_json
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            data = Path(folder)
            backend, clock = ReadinessBackend(), Clock()
            ctl = Controller(backend, data, clock=clock, monotonic=clock, start_worker=False)
            journal = data / 'transaction.json'
            atomic_json(journal, {'phase': 'pending', 'id': 'a' * 32, 'deadline': clock.now + 30})
            before = journal.read_bytes()
            backend.available = True
            clock.now += 10
            ctl.tick()
            self.assertEqual(backend.validation_attempts, [])
            self.assertFalse(ctl.view()['remote_saved'])
            self.assertEqual(journal.read_bytes(), before)
            self.assertEqual(backend.applied, [])
            ctl.close()

    def test_view_uses_snapshot_while_background_validation_is_blocked(self):
        from controller import Controller
        from unittest.mock import patch
        import threading
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend, clock = ReadinessBackend(available=True), Clock()
            ctl = Controller(backend, folder, clock=clock, monotonic=clock, start_worker=False)
            entered, release, viewed = threading.Event(), threading.Event(), threading.Event()
            original = backend.validate_profile
            def slow_validate(profile):
                entered.set()
                release.wait(5)
                return original(profile)
            def poll():
                ctl.view()
                viewed.set()
            clock.now += 10
            with patch.object(backend, 'validate_profile', side_effect=slow_validate):
                worker = threading.Thread(target=ctl.tick)
                viewer = threading.Thread(target=poll)
                worker.start()
                try:
                    self.assertTrue(entered.wait(2))
                    viewer.start()
                    self.assertTrue(viewed.wait(0.5), 'Tk-facing view must not wait behind native validation')
                finally:
                    release.set()
                    worker.join(2)
                    if viewer.ident is not None:
                        viewer.join(2)
            self.assertEqual(backend.applied, [])
            ctl.close()

    def test_view_does_not_query_native_status(self):
        from controller import Controller
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = ReadinessBackend()
            ctl = Controller(backend, folder, start_worker=False)
            with patch.object(backend, 'status', wraps=backend.status) as status:
                for _ in range(3):
                    self.assertEqual(ctl.view()['actual']['mode'], 'home')
                status.assert_not_called()
            ctl.close()

    def test_late_vdd_persists_validated_remote_without_applying_or_changing_intent(self):
        from controller import Controller, read_json
        from display_backend import DisplayBackend
        from test_backend import FakeAPI, route
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            data = Path(folder)
            api, clock = FakeAPI([route('LG', 0)]), Clock()
            backend = DisplayBackend(api=api)
            ctl = Controller(backend, data, clock=clock, monotonic=clock, start_worker=False)
            before = read_json(data / 'profiles.json', {}) or {}
            initial = ctl.view()
            self.assertFalse(initial['remote_saved'])
            self.assertEqual(api.calls, [])

            vdd = route('VDD', 0, active=False, kind='mttvdd', adapter=20)
            api.routes.append(vdd)
            clock.now += 10
            ctl.tick()

            view = ctl.view()
            self.assertTrue(view['remote_saved'], 'maintenance must seed the profile when VDD appears')
            self.assertTrue(view['remote_ready'])
            saved = read_json(data / 'profiles.json', {}) or {}
            self.assertEqual(saved['home'], before['home'])
            self.assertEqual(saved['remote']['outputs'][0]['monitor_path'], 'VDD')
            self.assertEqual([call[2] for call in api.calls], [0x60])  # VALIDATE, never APPLY.
            self.assertEqual(view['actual']['fingerprint'], initial['actual']['fingerprint'])
            self.assertEqual(view['selected_mode'], initial['selected_mode'])
            self.assertFalse(view['guard_enabled'])
            self.assertFalse((data / 'transaction.json').exists())
            self.assertFalse((data / 'state.json').exists())
            ctl.close()

    def test_remote_requires_confirmation_and_timeout_restores_home(self):
        path = ROOT / 'controller.py'
        self.assertTrue(path.exists(), 'Mode transaction controller is not implemented')
        spec = importlib.util.spec_from_file_location('controller', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            clock = Clock()
            ctl = module.Controller(backend, Path(folder), clock=clock, spawn_watchdog=lambda tx: None, start_worker=False)
            self.assertFalse(ctl.view()['guard_enabled'])
            ctl.switch('remote')
            self.assertEqual(backend.mode, 'remote')
            self.assertTrue(ctl.view()['pending'])
            self.assertEqual(ctl.view()['selected_mode'], 'home')
            clock.now += 31
            ctl.tick()
            self.assertEqual(backend.mode, 'home')
            self.assertFalse(ctl.view()['pending'])
            self.assertEqual(ctl.view()['selected_mode'], 'home')
            ctl.close()

    def test_confirm_persists_selected_mode_and_enables_guard(self):
        import sys
        sys.path.insert(0, str(ROOT))
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            ctl = Controller(backend, Path(folder), clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            ctl.confirm()
            self.assertEqual(ctl.view()['selected_mode'], 'remote')
            self.assertTrue(ctl.view()['guard_enabled'])
            self.assertFalse(ctl.view()['pending'])
            state = json.loads((Path(folder) / 'state.json').read_text(encoding='utf-8'))
            self.assertEqual(state['selected_mode'], 'remote')
            ctl.close()

    def test_watchdog_failure_prevents_any_display_apply(self):
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            def cannot_spawn(tx):
                raise RuntimeError('child could not start')
            ctl = Controller(backend, Path(folder), clock=Clock(), spawn_watchdog=cannot_spawn, start_worker=False)
            with self.assertRaisesRegex(RuntimeError, 'child could not start'):
                ctl.switch('remote')
            self.assertEqual(backend.applied, [])
            self.assertEqual(backend.mode, 'home')
            self.assertFalse(ctl.view()['pending'])
            ctl.close()

    def test_guard_preserves_user_selected_remote_after_parsec_changes_to_home(self):
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            clock = Clock()
            ctl = Controller(backend, Path(folder), clock=clock, spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            ctl.confirm()
            backend.mode = 'home'
            ctl.tick()
            clock.now += 3
            ctl.tick()
            self.assertEqual(backend.mode, 'remote')
            self.assertTrue(ctl.view()['guard_enabled'])
            ctl.close()

    def test_declined_remote_validation_does_not_write_transaction_or_change_outputs(self):
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            ctl = Controller(backend, Path(folder), clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            backend.fail_mode = 'remote'
            with self.assertRaisesRegex(ValueError, 'unsupported mode'):
                ctl.switch('remote')
            self.assertEqual(backend.mode, 'home')
            self.assertEqual(backend.applied, [])
            self.assertFalse((Path(folder) / 'transaction.json').exists())
            ctl.close()

    def test_crash_watchdog_rolls_back_expired_unconfirmed_transaction(self):
        from controller import Controller, rollback_watchdog
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            clock = Clock()
            ctl = Controller(backend, Path(folder), clock=clock, spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            rollback_watchdog(backend, Path(folder), ctl._pending['id'])
            self.assertEqual(backend.mode, 'home')
            ctl.tick()  # Maintenance reconciles the watchdog journal before publishing.
            self.assertFalse(ctl.view()['pending'])
            self.assertEqual(ctl.view()['actual']['mode'], 'home')
            ctl.close()

    def test_guard_stops_after_repeated_remote_failures_without_falling_back_to_physical(self):
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            clock = Clock()
            ctl = Controller(backend, Path(folder), clock=clock, spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            ctl.confirm()
            backend.mode = 'home'
            backend.fail_mode = 'remote'
            for _ in range(8):
                ctl.tick()
                clock.now += 70
            self.assertFalse(ctl.view()['guard_enabled'])
            self.assertIsNotNone(ctl.view()['error'])
            self.assertEqual(ctl.view()['selected_mode'], 'remote')
            self.assertEqual(backend.applied, ['remote'])
            ctl.close()

    def test_remote_guard_immediately_detaches_unexpected_physical_outputs(self):
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            ctl = Controller(backend, Path(folder), clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            ctl.confirm()
            backend.mode = 'home'
            ctl.tick()
            self.assertEqual(backend.mode, 'remote', 'Privacy mode cannot wait several seconds after detecting physical outputs')
            ctl.close()

    def test_timeout_restores_actual_previous_mode_not_stale_selected_mode(self):
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            clock = Clock()
            ctl = Controller(backend, Path(folder), clock=clock, spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            ctl.confirm()
            backend.mode = 'home'
            ctl.switch('remote')
            clock.now += 31
            ctl.tick()
            self.assertEqual(backend.mode, 'home')
            ctl.tick()
            clock.now += 10
            ctl.tick()
            self.assertEqual(backend.mode, 'home')
            self.assertEqual(ctl.view()['selected_mode'], 'home')
            ctl.close()

    def test_main_watchdog_announces_readiness_before_parent_applies(self):
        from controller import Controller
        from unittest.mock import patch, Mock
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            ctl = Controller(FakeBackend(), Path(folder), clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            child = Mock()
            child.poll.return_value = None
            with patch('controller.subprocess.Popen', return_value=child), patch('controller.time.sleep'):
                with self.assertRaisesRegex(RuntimeError, '복구'):
                    ctl._start_watchdog({'id': 'a' * 32})
            ctl.close()

    def test_startup_rereads_journal_under_operation_lock_before_recovering(self):
        from controller import Controller, atomic_json, data_lock as real_lock
        import controller
        from unittest.mock import patch
        from contextlib import contextmanager
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            data = Path(folder)
            backend = FakeBackend()
            first = Controller(backend, data, clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            first.switch('remote')
            transaction_id = first._pending['id']
            entered = []
            @contextmanager
            def lock_after_confirmation(path):
                with patch.object(controller, 'data_lock', real_lock):
                    first.confirm()
                entered.append(True)
                with real_lock(path):
                    yield
            with patch.object(controller, 'data_lock', lock_after_confirmation):
                second = Controller(backend, data, clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            self.assertTrue(entered, 'Constructor must lock before reading/recovering the journal')
            second.close()
            saved = json.loads((data / 'transaction.json').read_text())
            self.assertEqual(saved['id'], transaction_id)
            self.assertEqual(saved['phase'], 'confirmed')
            self.assertEqual(backend.applied, ['remote'])
            first.close()

    def test_crash_watchdog_retries_a_transient_backend_failure(self):
        from controller import Controller, rollback_watchdog
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            ctl = Controller(backend, Path(folder), clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            transaction_id = ctl._pending['id']
            original = backend.apply_profile
            attempts = []
            def transient(profile):
                attempts.append(profile['mode'])
                if len(attempts) == 1:
                    raise OSError('desktop temporarily inaccessible')
                return original(profile)
            with patch.object(backend, 'apply_profile', side_effect=transient), patch('controller.time.sleep'):
                rollback_watchdog(backend, Path(folder), transaction_id)
            self.assertEqual(attempts, ['home', 'home'])
            self.assertEqual(backend.mode, 'home')
            ctl.tick()
            self.assertFalse(ctl.view()['pending'])
            ctl.close()

    def test_isolated_successful_repairs_do_not_exhaust_guard_budget(self):
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            clock = Clock()
            ctl = Controller(backend, Path(folder), clock=clock, spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            ctl.confirm()
            for _ in range(6):
                clock.now += 3600
                backend.mode = 'home'
                ctl.tick()
                self.assertEqual(backend.mode, 'remote')
                ctl.tick()
                self.assertTrue(ctl.view()['guard_enabled'])
            ctl.close()

    def test_close_does_not_wait_forever_for_a_stuck_native_operation(self):
        from controller import Controller
        import threading
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            ctl = Controller(FakeBackend(), Path(folder), clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            held = threading.Event()
            release = threading.Event()
            finished = threading.Event()
            def operation():
                with ctl._lock:
                    held.set()
                    release.wait(5)
            worker = threading.Thread(target=operation)
            worker.start()
            held.wait(1)
            closer = threading.Thread(target=lambda: (ctl.close(), finished.set()))
            closer.start()
            try:
                self.assertTrue(finished.wait(1.5), 'Shutdown must defer rollback to its independent watchdog rather than block the GUI')
            finally:
                release.set()
                worker.join(2)
                closer.join(2)

    def test_close_does_not_rewrite_a_watchdog_completed_journal(self):
        from controller import Controller, atomic_json
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            ctl = Controller(backend, Path(folder), clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            ctl.switch('remote')
            saved = dict(ctl._pending)
            saved['phase'] = 'rolled_back'
            atomic_json(Path(folder) / 'transaction.json', saved)
            ctl.close()
            self.assertEqual(json.loads((Path(folder) / 'transaction.json').read_text())['phase'], 'rolled_back')

    def test_explicit_recovery_can_restore_saved_home_from_mixed_topology(self):
        from controller import Controller
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            backend = FakeBackend()
            ctl = Controller(backend, Path(folder), clock=Clock(), spawn_watchdog=lambda tx: None, start_worker=False)
            backend.mode = 'mixed'
            ctl.recover_home()
            self.assertEqual(backend.mode, 'home')
            self.assertTrue(ctl.view()['pending'])
            ctl.cancel()
            self.assertEqual(backend.mode, 'home', 'Mixed recovery rollback must stay on the safe explicit home profile')
            ctl.close()

class RefreshRateTests(unittest.TestCase):
    """Real CCD profile code over a fake API; no display is changed."""
    def setUp(self):
        from controller import Controller
        from display_backend import DisplayBackend
        from test_backend import FakeAPI, route
        temp = tempfile.TemporaryDirectory(dir=ROOT / 'tests')
        self.addCleanup(temp.cleanup)
        self.data, self.clock = Path(temp.name), Clock()
        self.lg = route('LG', 0)
        self.vdd = route('VDD', 0, active=False, kind='mttvdd', adapter=20)
        self.vdd['source_name'] = 'DISPLAY9'
        self.backend = DisplayBackend(api=FakeAPI([self.lg, self.vdd]))
        self.applied = []
        def apply(profile):
            self.applied.append(profile)
            remote = profile['mode'] == 'remote'
            self.lg['path'].flags, self.vdd['path'].flags = int(not remote), int(remote)
            if not remote:
                self.set_hz(profile['outputs'][0]['actual']['hz'])
            return self.backend.status()
        self.backend.apply_profile = apply
        self.ctl = Controller(self.backend, self.data, clock=self.clock, monotonic=self.clock,
                              spawn_watchdog=lambda tx: None, start_worker=False)
        self.addCleanup(self.ctl.close)

    def set_hz(self, hz):
        import native_types as N
        self.lg['path'].targetInfo.refreshRate = N.RATIONAL(round(hz * 1000), 1000)
        self.lg['desktop']['hz'] = hz

    def saved_hz(self):
        profiles = json.loads((self.data / 'profiles.json').read_text(encoding='utf-8'))
        return profiles['home']['outputs'][0]['actual']['hz']

    def test_background_refresh_drop_does_not_replace_saved_home(self):
        self.ctl.set_guard(True)
        self.set_hz(60.0)
        self.ctl.tick()
        self.assertEqual(self.saved_hz(), 143.981)
        self.assertEqual(self.applied, [])
        self.assertIn('주사율', self.ctl.view()['message'])
        self.set_hz(143.981)
        self.ctl.tick()
        self.assertNotIn('주사율', self.ctl.view()['message'])

    def test_round_trip_started_after_a_drop_returns_to_saved_refresh(self):
        self.set_hz(60.0)
        self.ctl.switch('remote')
        previous = self.ctl._pending['previous_profile']
        self.assertEqual(previous['outputs'][0]['actual']['hz'], 60.0, 'timeout restores the real prior layout')
        self.ctl.confirm()
        self.ctl.switch('home')
        self.assertEqual(self.applied[-1]['outputs'][0]['actual']['hz'], 143.981)
        self.assertEqual(self.saved_hz(), 143.981)

    def test_explicit_save_accepts_a_lower_refresh(self):
        self.set_hz(60.0)
        self.ctl.save_current()
        self.assertEqual(self.saved_hz(), 60.0)

    def test_background_refresh_increase_is_saved(self):
        self.set_hz(60.0)
        self.ctl.save_current()
        self.ctl.set_guard(True)
        self.set_hz(143.981)
        self.ctl.tick()
        self.assertEqual(self.saved_hz(), 143.981)


if __name__ == '__main__':
    unittest.main(verbosity=2)
