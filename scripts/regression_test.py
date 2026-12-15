"""Portable tests with no SRAC installation required."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from check_output import check
from deck import inspect, load, render

ASSETS = Path(__file__).resolve().parents[1] / "assets"


class Regression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hist = load(ASSETS / "HIST_XYZ3D_init.yaml")
        cls.core = load(ASSETS / "COREBN_XYZ3D_go.yaml")
        cls.b16 = load(ASSETS / "B16N.yaml")

    def test_reference_files(self):
        expected = json.loads((ASSETS / "expected.json").read_text())
        self.assertEqual(len(expected), 4)
        for name, digest in expected.items():
            with self.subTest(name=name):
                cfg = load(ASSETS / name)
                text, report = render(cfg, self.hist if name.startswith("COREBN") else None)
                self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), digest)
                self.assertEqual(report["syntax"], "SYNTAX_PASS")

    def test_controls(self):
        cfg = copy.deepcopy(self.b16)
        cfg["cases"][0]["controls"].pop()
        with self.assertRaisesRegex(ValueError, "20 IC"):
            render(cfg)

    def test_bmic(self):
        cfg = copy.deepcopy(self.b16)
        cfg["cases"][0]["materials"][1]["name"] = "B16WX02X"
        with self.assertRaisesRegex(NotImplementedError, "BMIC"):
            render(cfg)

    def test_history(self):
        cfg = copy.deepcopy(self.core)
        cfg["fuel_loading"][0]["id"] = "MISSING"
        with self.assertRaisesRegex(ValueError, "unregistered"):
            render(cfg, self.hist)

    def test_schedule(self):
        cfg = copy.deepcopy(self.core)
        cfg["period_hours"].pop()
        with self.assertRaisesRegex(ValueError, "period_hours"):
            render(cfg)

    def test_format(self):
        deck, _ = render(self.b16)
        for line in ("\tB16N", " XB000000 0 0 1.0", "x"*73):
            with self.subTest(line=line), self.assertRaises(ValueError):
                inspect([line]+deck.splitlines()[1:], "srac")

    def test_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            logs = [path / "06", path / "99"]
            logs[1].write_text("K-EFF= 1.00152 K-INF= 1.00152")
            for name in ("CONTA000", "B16NA010", "B16NA01N", "B16NA01Z"):
                (path / name).write_text("sample")
            for marker, status in [("END CASE", "CHECK_LOG"),
                                   ("END OF SRAC CALCULATION", "EXECUTION_PASS"),
                                   ("END OF SRAC CALCULATION\nERROR STOP", "CHECK_LOG")]:
                logs[0].write_text(marker)
                self.assertEqual(check("srac", logs, path, 0, "B16N")["status"], status)


if __name__ == "__main__":
    unittest.main(verbosity=2)

