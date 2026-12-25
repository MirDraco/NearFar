import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from test_controller import FakeBackend

ROOT = Path(__file__).resolve().parents[1]


class DriverSetupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=ROOT / 'tests')
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.backend = FakeBackend()

    def test_driver_readiness_waits_for_valid_virtual_route_without_applying(self):
        from driver_setup import check_driver_display
        from unittest.mock import patch
        with patch.object(self.backend, 'default_remote_profile', side_effect=[ValueError('Not enumerated'), {'mode': 'remote'}]) as route:
            waits = []
            check_driver_display(self.backend, wait=waits.append)
        self.assertEqual(route.call_count, 2)
        self.assertEqual(len(waits), 1)
        self.assertEqual(self.backend.applied, [])

    def test_driver_readiness_never_treats_healthy_pnp_as_virtual_route(self):
        from driver_setup import check_driver_display
        from unittest.mock import patch
        with patch.object(self.backend, 'default_remote_profile', side_effect=ValueError('No MttVDD')):
            with self.assertRaisesRegex(RuntimeError, 'virtual display'):
                check_driver_display(self.backend, wait=lambda _: None)
        self.assertEqual(self.backend.applied, [])
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_setup_readiness_cli_never_constructs_controller_or_uses_profiles(self):
        import main
        from unittest.mock import patch
        with patch('display_backend.DisplayBackend', return_value=self.backend), \
             patch('controller.Controller', side_effect=AssertionError('Must not construct controller')), \
             patch('main.default_data_dir', side_effect=AssertionError('Must not load saved profiles')):
            self.assertEqual(main.main(['--check-driver-display']), 0)
        self.assertEqual(self.backend.applied, [])

    def test_setup_readiness_reports_several_virtual_monitors_separately(self):
        import main
        from display_backend import MultipleVirtualDisplays
        from unittest.mock import patch
        with patch('display_backend.DisplayBackend', return_value=self.backend), patch('driver_setup.time.sleep'), \
             patch.object(self.backend, 'default_remote_profile', side_effect=MultipleVirtualDisplays('two')):
            self.assertEqual(main.main(['--check-driver-display']), 3)
        self.assertEqual(self.backend.applied, [])

    def test_error_log_directory_accepts_equals_form(self):
        import main
        self.assertEqual(main.error_log_dir(['--status', '--data-dir=' + str(self.folder)]), self.folder / 'logs')

    def test_driver_installation_hooks_are_gone(self):
        import main
        for flag in ('--prepare-driver', '--finish-driver', '--discard-driver-snapshot'):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main.arguments([flag])
            self.assertEqual(error.exception.code, 2)
