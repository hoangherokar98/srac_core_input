"""Portable tests with no SRAC installation required."""
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
import classic
import pij_template as pij

from check_output import check
from deck import SRAC, inspect, load, render, validate_srac_lines

ASSETS = Path(__file__).resolve().parents[1] / "assets"


class Regression(unittest.TestCase):
    def check_fa02_export(self, deck, succeeds):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "source.inp"
            out = Path(tmp) / "output.inp"
            src.write_bytes(deck)
            run = subprocess.run(
                [sys.executable, "-B", classic.__file__, str(src), "--mode", "srac", "-o", str(out)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(run.returncode, 0 if succeeds else 1, run.stdout + run.stderr)
            self.assertEqual(out.exists(), succeeds)
            if succeeds:
                self.assertEqual(out.read_bytes(), deck)
            else:
                self.assertIn("PIJ:RX", json.loads(run.stdout)["reason"])

    def test_fa02_cumulative_rx(self):
        deck = (ASSETS / "FA02.inp").read_bytes()
        trace = []
        diagnostics, _ = validate_srac_lines(deck.decode("ascii").splitlines(), SRAC, "sracMax", trace=trace)
        self.assertEqual(diagnostics, [])
        rx = trace[0]["rx"][1]
        expected = [i * 1.275 for i in range(11)] + [13.3875, 13.62546635]
        self.assertEqual(len(rx), len(expected))
        for actual, value in zip(rx, expected):
            self.assertAlmostEqual(actual, value)
        self.check_fa02_export(deck, succeeds=True)

    def test_fa02_repeated_rx_blocks_export(self):
        deck = (ASSETS / "FA02.inp").read_bytes()
        self.assertEqual(deck.count(b"10*1.275"), 1)
        self.check_fa02_export(deck.replace(b"10*1.275", b"10(1.275)"), succeeds=False)

    def test_pin_temperature_and_rx(self):
        source = pij.template("Test")
        fields = {"TEST.FUELX01X.temperature_K": "950", "TEST.rx_cm.3": "0.411"}
        data, report = pij.build(source, {"set": fields})
        self.assertEqual(data, source.replace(b"900.0 ", b"950.0 ").replace(b"0.412 ", b"0.411 "))
        self.assertEqual(len(report["edits"]), 2)
        self.assertEqual(report["warning_count"], 0)

    def test_assembly_water_scope(self):
        source = pij.template("B0A8")
        data, report = pij.build(source, {"set": {"B0A8.B001X01X.temperature_K": "585.0"}})
        self.assertEqual(data, source.replace(b"B001X01X  0 4  583.85", b"B001X01X  0 4  585.00"))
        self.assertEqual(len(report["edits"]), 1)

    def test_assembly_rings(self):
        source = pij.template("A0A8")
        request = {"case": "A0A8", "from_cm": [0, ".40960", ".41780", ".47500"],
                   "to_cm": [0, ".40800", ".41780", ".47500"], "count": 72}
        data, _ = pij.build(source, {"rings": [request]})
        self.assertEqual(data, source.replace(b"0.40960 ", b"0.40800 "))
        with self.assertRaisesRegex(ValueError, "modeled pins"):
            pij.build(source, {"rings": [dict(request, count=1)]})

    def test_reject_invalid_pij_changes(self):
        for field, value in [("FUELX01X.temperature_K", "950.01"), ("rx_cm.3", "0.499"),
                             ("unknown", "1"), ("FUELX01X.density.XU050000", "-1")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                pij.build(pij.template("Test"), {"set": {"TEST." + field: value}})

    def test_classic_layout(self):
        for source in (ASSETS / "SMR37").glob("*.inp"):
            self.assertEqual(classic.render(classic.extract(source), [], {}), source.read_bytes())
        sample = b"* ruler   \r\n  12  12   / 12  \r\n\r\n"
        self.assertEqual(classic.render(sample, [[2, 7, "12", "15"]], {}),
                         b"* ruler   \r\n  12  15   / 12  \r\n\r\n")
        for change in ([[2,7,"12","100"]], [[2,7,"13","15"]], [[1,3,"r","R"]],
                       [[2,7,"12","15"], [2,8,"5","0"]]):
            with self.assertRaises(ValueError):
                classic.render(sample, change, {})

    def test_classic_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "test.sh"
            source.write_bytes(b"#!/bin/csh\ncat - << END_DATA | $LM\n$LIB/pds  O F\nEND_DATA\nexit\n")
            data = classic.extract(source)
            with self.assertRaises(classic.Missing):
                classic.render(data, [], {})
            self.assertEqual(classic.render(data, [], {"LIB": "lib"}), b"lib/pds  O F\n")
            source.write_bytes(source.read_bytes() * 2)
            with self.assertRaises(ValueError):
                classic.extract(source)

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

