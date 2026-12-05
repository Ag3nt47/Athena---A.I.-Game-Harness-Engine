import tempfile
import unittest
from pathlib import Path

from athena.preflight import run_preflight


class PreflightTests(unittest.TestCase):
    def test_preflight_never_enables_input(self):
        with tempfile.TemporaryDirectory() as folder:
            checks = {check.name: check for check in run_preflight(Path(folder), minimum_free_gib=0)}
        self.assertFalse(checks["input_opt_in"].passed)
        self.assertFalse(checks["runtime_mode"].passed)

    def test_relative_data_root_is_rejected(self):
        checks = {check.name: check for check in run_preflight(Path("relative"), minimum_free_gib=0)}
        self.assertFalse(checks["data_root_absolute"].passed)


if __name__ == "__main__":
    unittest.main()
