import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from controller import data_lock

class LockTests(unittest.TestCase):
    def test_operation_lock_reports_contention_instead_of_applying_concurrently(self):
        import tempfile
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests') as directory:
            import msvcrt
            with patch.object(msvcrt, 'locking', side_effect=OSError('busy')):
                with patch('controller.time.monotonic', side_effect=[0, 16]):
                    with self.assertRaisesRegex(RuntimeError, '전환'):
                        with data_lock(directory):
                            self.fail('Should not enter while held')

if __name__ == '__main__':
    unittest.main(verbosity=2)
