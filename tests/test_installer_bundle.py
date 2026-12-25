import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallerContents(unittest.TestCase):
    def test_setup_ships_no_display_driver_or_driver_installer(self):
        source = (ROOT / 'installer/NearFar.iss').read_text(encoding='utf-8-sig')
        files = source.split('[Files]\n', 1)[1].split('[InstallDelete]', 1)[0]
        for name in ('bundle', 'MttVDD', 'nefcon', '.inf', '.cat'):
            self.assertNotIn(name.casefold(), files.casefold())
        shipped = [p.name for p in (ROOT / 'installer').rglob('*') if p.suffix in ('.inf', '.cat', '.dll', '.exe')]
        self.assertEqual(shipped, [])

    def test_helper_has_no_driver_or_registry_write_calls(self):
        source = (ROOT / 'installer/driver.cpp').read_text(encoding='utf-8')
        for call in ('CreateProcess', 'RegSetValue', 'RegCreateKey', 'CopyFile', 'CreateDirectory',
                     'DiInstallDevice', 'SetupCopyOEMInf', 'SetupDiBuildDriverInfoList'):
            self.assertNotIn(call, source)

    def test_notices_cover_the_installer(self):
        self.assertRegex((ROOT / 'installer/notices/InnoSetup.txt').read_text(), r'(?i)copyright')
