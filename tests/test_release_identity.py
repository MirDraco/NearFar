from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import main

ROOT = Path(__file__).resolve().parents[1]


class ReleaseIdentity(unittest.TestCase):
    def test_new_users_store_their_files_under_nearfar(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            self.assertEqual(main.default_data_dir(), Path(folder) / 'NearFar')
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_existing_profile_directory_is_reused_without_moving_files(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            old = Path(folder) / 'MirDisplaySwitch'
            old.mkdir()
            saved = old / 'profiles.json'
            saved.write_bytes(b'{"home": {}}')
            self.assertEqual(main.default_data_dir(), old)
            self.assertEqual(saved.read_bytes(), b'{"home": {}}')
            self.assertFalse((Path(folder) / 'NearFar').exists())

    def test_empty_new_directory_does_not_hide_legacy_layouts(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            current, legacy = Path(folder) / 'NearFar', Path(folder) / 'MirDisplaySwitch'
            current.mkdir()
            legacy.mkdir()
            saved = legacy / 'profiles.json'
            saved.write_bytes(b'{"home": {}}')
            self.assertEqual(main.default_data_dir(), legacy)
            self.assertEqual(saved.read_bytes(), b'{"home": {}}')
            self.assertEqual(list(current.iterdir()), [])

    def test_legacy_preferences_beat_a_new_lock_and_log(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            current, legacy = Path(folder) / 'NearFar', Path(folder) / 'MirDisplaySwitch'
            (current / 'logs').mkdir(parents=True)
            (current / 'operation.lock').write_bytes(b'0')
            legacy.mkdir()
            (legacy / 'language.json').write_bytes(b'{"language":"ko"}')
            self.assertEqual(main.default_data_dir(), legacy)

    def test_recovery_takes_priority_over_populated_alternate_directory(self):
        records = (
            ('transaction.json', b'{"phase":"switching"}'),
            ('transaction.json', b'{"phase":"pending"}'),
            ('transaction.json', b'not json'),
            ('transaction.json', b'{"phase":"unknown"}'),
            ('transaction.json', b'null'),
            ('driver-install-home.json', b'{"version":2}'),
        )
        for name, contents in records:
            for recovery in ('NearFar', 'MirDisplaySwitch'):
                with self.subTest(name=name, contents=contents, recovery=recovery), \
                     tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
                    for dirname in ('NearFar', 'MirDisplaySwitch'):
                        data = Path(folder) / dirname
                        data.mkdir()
                        (data / 'profiles.json').write_bytes(b'{"home": {}}')
                    owner = Path(folder) / recovery
                    record = owner / name
                    record.write_bytes(contents)
                    self.assertEqual(main.default_data_dir(), owner)
                    self.assertEqual(record.read_bytes(), contents)

    def test_dual_recovery_fails_without_touching_either_directory(self):
        for other_name, other_contents in (
            ('transaction.json', b'{"phase":"switching"}'),
            ('transaction.json', b'invalid json'),
            ('driver-install-home.json', b'{"version":2}'),
        ):
            with self.subTest(name=other_name, contents=other_contents), \
                 tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
                current, legacy = Path(folder) / 'NearFar', Path(folder) / 'MirDisplaySwitch'
                current.mkdir()
                legacy.mkdir()
                primary, other = current / 'transaction.json', legacy / other_name
                primary.write_bytes(b'{"phase":"pending"}')
                other.write_bytes(other_contents)
                with self.assertRaisesRegex(RuntimeError, r'(?is)NearFar.*MirDisplaySwitch.*back up') as caught:
                    main.default_data_dir()
                self.assertIn(str(primary), str(caught.exception))
                self.assertIn(str(other), str(caught.exception))
                self.assertEqual(list(current.iterdir()), [primary])
                self.assertEqual(list(legacy.iterdir()), [other])
                self.assertEqual(primary.read_bytes(), b'{"phase":"pending"}')
                self.assertEqual(other.read_bytes(), other_contents)

    def test_completed_journals_do_not_take_priority_over_nearfar(self):
        for phase in ('aborted', 'confirmed', 'rolled_back'):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as folder, \
                 patch.dict(os.environ, {'LOCALAPPDATA': folder}):
                current, legacy = Path(folder) / 'NearFar', Path(folder) / 'MirDisplaySwitch'
                current.mkdir()
                legacy.mkdir()
                (current / 'profiles.json').write_bytes(b'{"home": {}}')
                (legacy / 'transaction.json').write_text(f'{{"phase":"{phase}"}}', encoding='utf-8')
                self.assertEqual(main.default_data_dir(), current)

    def test_conflict_exits_with_original_error_and_does_not_retry_selection(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            for dirname in ('NearFar', 'MirDisplaySwitch'):
                data = Path(folder) / dirname
                data.mkdir()
                (data / 'transaction.json').write_bytes(b'{"phase":"pending"}')
            before = sorted(Path(folder).glob('*/*'))
            stderr = io.StringIO()
            with patch.object(sys, 'argv', [str(ROOT / 'main.py'), '--initialize']), \
                 patch('display_backend.DisplayBackend'), redirect_stderr(stderr), \
                 self.assertRaises(SystemExit) as caught:
                runpy.run_path(sys.argv[0], run_name='__main__')
            self.assertEqual(caught.exception.code, 1)
            self.assertRegex(stderr.getvalue(), r'(?is)NearFar.*MirDisplaySwitch.*back up')
            self.assertNotIn('During handling of the above exception', stderr.getvalue())
            self.assertEqual(sorted(Path(folder).glob('*/*')), before)

    def test_status_does_not_resolve_or_create_a_data_directory(self):
        backend = Mock()
        backend.status.return_value = {'mode': 'home'}
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}), \
             patch('display_backend.DisplayBackend', return_value=backend), \
             patch.object(main, 'default_data_dir', side_effect=AssertionError('status does not use app data')), \
             redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(main.main(['--status']), 0)
            self.assertIn('"mode": "home"', stdout.getvalue())
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_failed_status_does_not_create_a_data_directory_for_logging(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            stderr = io.StringIO()
            with patch.object(sys, 'argv', [str(ROOT / 'main.py'), '--status']), \
                 patch('display_backend.DisplayBackend', side_effect=RuntimeError('display query failed')), \
                 redirect_stderr(stderr), self.assertRaises(SystemExit) as caught:
                runpy.run_path(sys.argv[0], run_name='__main__')
            self.assertEqual(caught.exception.code, 1)
            self.assertIn('display query failed', stderr.getvalue())
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_error_before_directory_selection_does_not_create_a_log(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            stderr = io.StringIO()
            with patch.object(sys, 'argv', [str(ROOT / 'main.py'), '--initialize', '--data-dir', folder]), \
                 patch('display_backend.DisplayBackend', side_effect=RuntimeError('backend unavailable')), \
                 redirect_stderr(stderr), self.assertRaises(SystemExit) as caught:
                runpy.run_path(sys.argv[0], run_name='__main__')
            self.assertEqual(caught.exception.code, 1)
            self.assertIn('backend unavailable', stderr.getvalue())
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_validate_uses_legacy_profile_without_writing_a_lock_or_state(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'LOCALAPPDATA': folder}):
            current, legacy = Path(folder) / 'NearFar', Path(folder) / 'MirDisplaySwitch'
            current.mkdir()
            legacy.mkdir()
            saved = legacy / 'profiles.json'
            saved.write_bytes(b'{"home":{"mode":"home","saved":true}}')
            backend = Mock()
            backend.status.return_value = {'mode': 'home', 'vdd_available': False}
            backend.validate_profile.return_value = {'valid': True}
            with patch('display_backend.DisplayBackend', return_value=backend), redirect_stdout(io.StringIO()):
                self.assertEqual(main.main(['--validate', 'home']), 0)
            backend.validate_profile.assert_called_once_with({'mode': 'home', 'saved': True})
            backend.apply_profile.assert_not_called()
            self.assertEqual(list(current.iterdir()), [])
            self.assertEqual(list(legacy.iterdir()), [saved])
            self.assertEqual(saved.read_bytes(), b'{"home":{"mode":"home","saved":true}}')

    def test_distribution_uses_nearfar_display_names_and_017_version(self):
        wizard = (ROOT / 'installer/NearFar.iss').read_text(encoding='utf-8-sig')
        version = (ROOT / 'packaging/NearFar.version.txt').read_text(encoding='utf-8')
        readme = (ROOT / 'packaging/Readme-NearFar.txt').read_text(encoding='utf-8')
        visible = wizard.split('[Code]', 1)[0].splitlines()
        visible = '\n'.join(line for line in visible if not line.startswith('AppMutex='))
        self.assertNotRegex('\n'.join((visible, version, readme)), r'(?i)(미르|\bmir\b|mirdisplayswitch)')
        self.assertIn('AppVersion=0.1.7', wizard)
        self.assertIn('VersionInfoVersion=0.1.7.0', wizard)
        self.assertIn('OutputBaseFilename=NearFar-Setup-0.1.7', wizard)
        self.assertIn('filevers=(0, 1, 7, 0), prodvers=(0, 1, 7, 0)', version)
        self.assertRegex(readme, re.compile(r'^NearFar .*0\.1\.7 beta'))
        self.assertIn('‘원격’', readme)
        self.assertNotRegex((ROOT / 'main.py').read_text(encoding='utf-8'), r'Mir Display Switch|미르 화면 전환')

    def test_new_autostart_uses_nearfar_and_ignores_unrelated_legacy_install(self):
        import subprocess
        import winreg
        from controller import Controller
        from test_controller import FakeBackend

        with tempfile.TemporaryDirectory() as folder:
            launcher = Path(folder) / 'NearFar.exe'
            target = subprocess.list2cmdline([str(launcher), '--tray'])
            old = r'"C:\Older App\MirDisplaySwitch.exe" --tray'
            entries = {'MirDisplaySwitch': old}

            def query(key, name):
                if name not in entries:
                    raise FileNotFoundError(name)
                return entries[name], winreg.REG_SZ

            def remove(key, name):
                if name not in entries:
                    raise FileNotFoundError(name)
                entries.pop(name)

            with patch.object(winreg, 'OpenKey'), patch.object(winreg, 'CreateKeyEx'), \
                 patch.object(winreg, 'QueryValueEx', side_effect=query), \
                 patch.object(winreg, 'DeleteValue', side_effect=remove), \
                 patch.object(winreg, 'SetValueEx', side_effect=lambda key, name, _, kind, value: entries.update({name: value})):
                ctl = Controller(FakeBackend(), folder, launcher=launcher, start_worker=False)
                self.assertFalse(ctl.view()['startup_enabled'])
                self.assertTrue(ctl.set_startup(True)['startup_enabled'])
                self.assertEqual(entries, {'NearFar': target, 'MirDisplaySwitch': old})
                self.assertFalse(ctl.set_startup(False)['startup_enabled'])
                self.assertEqual(entries, {'MirDisplaySwitch': old})
                entries['MirDisplaySwitch'] = target
                self.assertTrue(ctl._startup_is_enabled())
                self.assertTrue(ctl.set_startup(True)['startup_enabled'])
                self.assertEqual(entries, {'NearFar': target})
