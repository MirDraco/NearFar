import re
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class SetupSafety(unittest.TestCase):
    def test_setup_guides_users_to_the_official_driver_and_only_detects_it(self):
        src = (ROOT / 'installer/NearFar.iss').read_text(encoding='utf-8-sig')
        self.assertIn('function UpdateReadyMemo', src)
        self.assertIn("CustomMessage('DriverPlan')", src)
        self.assertIn('SetupLogging=yes', src)
        self.assertIn('https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/tag/26.12.3', src)
        self.assertIn("ShellExecAsOriginalUser('open','{#VddPage}'", src)
        self.assertIn("CreateCustomPage(wpInstalling", src)
        self.assertIn("UserHook('--check-driver-display')", src)
        self.assertEqual(set(re.findall(r"CallBroker\('([^']+)'", src)), {'user-token', 'probe'})
        click = src.split('procedure GuideGetClick', 1)[1].split('procedure GuideCheckClick', 1)[0]
        self.assertLess(click.index("CallBroker('user-token',True)"), click.index('ShellExecAsOriginalUser'))
        self.assertIn('except', click)

    def test_machine_and_original_user_boundaries(self):
        path=ROOT/'installer/NearFar.iss'
        self.assertTrue(path.is_file(),'missing native installation wizard')
        src=path.read_text(encoding='utf-8-sig')
        for text in ['PrivilegesRequired=admin','SetupMutex=','AppMutex=Local\\MirDisplaySwitch.Interactive','CloseApplications=no','RestartApplications=no','ExecAsOriginalUser','WizardSilent','user-token','Korean.isl','PrepareToInstall','GetNamedSecurityInfoW']:
            self.assertIn(text,src)
        self.assertNotRegex(src,r'(?im)^\[(Run|UninstallRun|Registry)\]')
        self.assertNotRegex(src,r'(?im)^.*(?:restartreplace|users-modify|uninsdeletekey|uninsdeletevalue|runascurrentuser).*$')
