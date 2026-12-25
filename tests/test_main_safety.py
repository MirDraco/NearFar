import unittest
from unittest.mock import patch
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

class MainSafetyTests(unittest.TestCase):
    def test_interactive_launch_does_not_start_during_setup(self):
        import main
        with patch.object(main, 'setup_in_progress', return_value=True), patch('display_backend.DisplayBackend', side_effect=AssertionError('Setup owns this interval')):
            with self.assertRaisesRegex(RuntimeError, 'Setup'):
                main.main([])

    def test_launch_entrypoint_can_be_imported_without_querying_or_applying_displays(self):
        import main
        args = main.arguments(['--tray'])
        self.assertTrue(args.tray)
        self.assertFalse(args.status)


    def test_initialize_does_not_cancel_an_existing_unconfirmed_transaction(self):
        import main
        from controller import atomic_json
        from test_controller import FakeBackend
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            data = Path(folder)
            tx = {'version': 1, 'id': 'b' * 32, 'phase': 'pending', 'deadline': 9999999999,
                  'previous_profile': {'mode': 'home'}, 'target_profile': {'mode': 'remote'},
                  'previous_mode': 'home', 'target_mode': 'remote', 'previous_selected': 'home'}
            atomic_json(data / 'transaction.json', tx)
            fake = type('BackendModule', (), {'DisplayBackend': FakeBackend})
            with patch.dict(sys.modules, {'display_backend': fake}):
                with self.assertRaisesRegex(RuntimeError, '전환'):
                    main.main(['--initialize', '--data-dir', str(data)])
            import json
            saved = json.loads((data / 'transaction.json').read_text())
            self.assertEqual(saved['phase'], 'pending')

    def test_read_only_initialization_cannot_construct_a_recovering_controller(self):
        import main
        from test_controller import FakeBackend
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as folder:
            fake = type('BackendModule', (), {'DisplayBackend': FakeBackend})
            with patch.dict(sys.modules, {'display_backend': fake}), patch('controller.Controller', side_effect=AssertionError('recovering controller must not be constructed')):
                main.main(['--initialize', '--data-dir', folder])

if __name__ == '__main__':
    unittest.main(verbosity=2)
