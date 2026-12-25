import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

class SourcePackageTests(unittest.TestCase):
    def test_release_build_targets_nearfar_with_windows_version_metadata(self):
        import build_app
        options = build_app.pyinstaller_options()
        self.assertEqual(options[options.index('--name') + 1], 'NearFar')
        self.assertEqual(Path(options[options.index('--icon') + 1]), ROOT / 'assets' / 'app.ico')
        metadata = Path(options[options.index('--version-file') + 1]).read_text(encoding='utf-8')
        self.assertIn("StringStruct('ProductName', 'NearFar')", metadata)
        self.assertIn("StringStruct('OriginalFilename', 'NearFar.exe')", metadata)

    def test_notices_cover_tcl_math_library_and_microsoft_runtime(self):
        notices = ROOT / 'packaging' / 'notices'
        self.assertIn('LibTom license', (notices / 'libtommath-LICENSE.txt').read_text(encoding='utf-8'))
        self.assertIn('VCRUNTIME140.dll', (notices / 'Microsoft-Runtime-NOTICE.txt').read_text(encoding='utf-8'))

    def test_packaged_ui_resource_check_does_not_open_display_backend(self):
        import main
        fake = type('BackendModule', (), {'DisplayBackend': lambda: self.fail('no display backend for UI check')})
        with patch.dict(sys.modules, {'display_backend': fake}):
            self.assertEqual(main.main(['--check-ui']), 0)

    def test_entrypoint_has_no_implicit_startup_registration(self):
        import main
        from test_controller import FakeBackend
        import tempfile
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            fake = type('BackendModule', (), {'DisplayBackend': FakeBackend})
            with patch.dict(sys.modules, {'display_backend': fake}), patch('controller.Controller.set_startup', side_effect=AssertionError('must remain opt-in')):
                self.assertEqual(main.main(['--initialize', '--data-dir', folder]), 0)

if __name__ == '__main__':
    unittest.main(verbosity=2)
