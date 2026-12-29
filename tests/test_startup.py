import tempfile
import unittest
from pathlib import Path

from manage import fresh_checkpoint


class StartupTests(unittest.TestCase):
    def test_checkpoint_must_be_recent_and_from_current_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            self.assertIsNone(fresh_checkpoint(path, 100, 120))
            path.write_text('{"at":110}', encoding="utf8")
            self.assertIsNone(fresh_checkpoint(path, 111, 120))
            self.assertIsNone(fresh_checkpoint(path, 100, 261))
            self.assertIsNone(fresh_checkpoint(path, 100, 109))
            self.assertEqual(fresh_checkpoint(path, 110, 120), {"at": 110})
