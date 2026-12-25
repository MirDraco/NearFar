"""Release checks exercise frozen payloads without installing or switching modes."""
import importlib.util
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]


def tool():
    spec = importlib.util.spec_from_file_location('nearfar_release_check', ROOT / 'packaging' / 'check_payload.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseCheckTests(TestCase):
    def test_command_set_never_switches_modes(self):
        release = tool()
        commands = release.frozen_checks(Path('C:/fixture/user'), has_saved_profiles=True)
        self.assertEqual([args[0] for args in commands],
                         ['--check-ui', '--status', '--initialize', '--validate', '--validate'])
        self.assertEqual([args[1] for args in commands if args[0] == '--validate'], ['home', 'remote'])
        for args in commands:
            self.assertEqual(args[-2:], ['--data-dir', str(Path('C:/fixture/user'))])

    def test_without_persisted_profiles_it_only_checks_display_and_ui(self):
        release = tool()
        commands = release.frozen_checks(Path('C:/fixture/user'), has_saved_profiles=False)
        self.assertEqual([args[0] for args in commands], ['--check-ui', '--status'])
