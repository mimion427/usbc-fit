"""Hand-calculated acceptance checks (cases/acceptance/)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from usbc_fit.compare import compare_cases  # noqa: E402
from usbc_fit.engine import evaluate  # noqa: E402
from usbc_fit.model import load_case  # noqa: E402

CASES = ROOT / "cases" / "acceptance"


def run(name: str) -> dict:
    return evaluate(load_case(CASES / name))


def margin(cable: dict, seg_index: int = 0) -> tuple[float, float]:
    seg = cable["segments"][seg_index]
    return seg["x"]["margin"]["nominal"], seg["y"]["margin"]["nominal"]


class AcceptanceTest(unittest.TestCase):
    def test_01_thin(self):
        r = run("case-01.json")
        self.assertEqual(r["overall_status"], "pass")
        c = r["cables"][0]
        self.assertEqual(c["front_position"]["nominal"], 0.25)
        self.assertEqual(margin(c), (0.2, 0.2))

    def test_02_wide_a_stays_outside(self):
        r = run("case-02.json")
        self.assertEqual(r["overall_status"], "pass")
        c = r["cables"][0]
        self.assertEqual(c["front_position"]["nominal"], -0.3)
        self.assertEqual(c["segments"][0]["overlaps_wall"], "no")
        conn, metal = r["components"]
        self.assertEqual((conn["x"]["margin"]["nominal"], conn["y"]["margin"]["nominal"]), (0.43, 0.47))
        self.assertEqual((metal["x"]["margin"]["nominal"], metal["y"]["margin"]["nominal"]), (0.75, 0.85))

    def test_03_wide_b_blocked(self):
        r = run("case-03.json")
        self.assertEqual(r["overall_status"], "blocked")
        c = r["cables"][0]
        self.assertEqual(c["status"], "blocked")
        self.assertEqual(margin(c), (-0.6, -0.35))
        self.assertIn("壳外表面", c["first_blocking_location"])

    def test_04_enlarge_both_axes(self):
        r = run("case-04.json")
        self.assertEqual(r["overall_status"], "pass")
        self.assertEqual(margin(r["cables"][0]), (0.1, 0.1))

    def test_05_enlarge_width_only_still_blocked(self):
        r = run("case-05.json")
        self.assertEqual(r["overall_status"], "blocked")
        mx, my = margin(r["cables"][0])
        self.assertAlmostEqual(mx, 0.1)
        self.assertAlmostEqual(my, -0.35)

    def test_06_revision_degraded_and_restored(self):
        before = run("case-02.json")
        after = run("case-06a.json")
        restored = run("case-06b.json")
        self.assertEqual(before["overall_status"], "pass")
        self.assertEqual(after["overall_status"], "blocked")
        self.assertEqual(after["cables"][0]["front_position"]["nominal"], 0.15)
        self.assertEqual(restored["overall_status"], "pass")
        cmp = compare_cases(load_case(CASES / "case-02.json"), load_case(CASES / "case-06a.json"))
        self.assertTrue(cmp["ok"])
        self.assertEqual(cmp["overall"]["change"], "degraded")
        self.assertEqual(cmp["cables"][0]["after_status"], "blocked")
        self.assertEqual(cmp["changes"][0]["item"], "d")
        self.assertAlmostEqual(cmp["changes"][0]["delta"], 0.45)

    def test_07_segmented_shield(self):
        r = run("case-07.json")
        self.assertEqual(r["overall_status"], "pass")
        c = r["cables"][0]
        narrow, wide = c["segments"]
        self.assertEqual(narrow["overlaps_wall"], "definite")
        self.assertEqual(margin(c, 0), (0.2, 0.2))
        self.assertEqual(wide["overlaps_wall"], "no")
        self.assertIn("0.15", wide["note"])

    def test_08_tolerance_crosses_zero(self):
        r = run("case-08.json")
        self.assertEqual(r["overall_status"], "review")
        c = r["cables"][0]
        self.assertAlmostEqual(c["front_position"]["lo"], -0.09)
        self.assertAlmostEqual(c["front_position"]["hi"], 0.07)
        self.assertEqual(c["axial"]["state"], "uncertain")

    def test_09_connector_blocks_first(self):
        r = run("case-09.json")
        self.assertEqual(r["overall_status"], "blocked")
        conn = r["components"][0]
        self.assertEqual(conn["part"], "connector")
        self.assertEqual(conn["status"], "blocked")
        self.assertAlmostEqual(conn["x"]["margin"]["nominal"], -0.07)
        self.assertIn("母座", r["first_blocking_location"])

    def test_10_zero_axial_margin(self):
        r = run("case-10.json")
        self.assertEqual(r["overall_status"], "review")
        c = r["cables"][0]
        self.assertEqual(c["axial"]["state"], "zero")

    def test_11_missing_inputs(self):
        r = run("case-11a.json")
        self.assertEqual(r["overall_status"], "missing")
        self.assertTrue(any("s" in m for m in r["missing"]))
        r = run("case-11b.json")
        self.assertEqual(r["overall_status"], "missing")
        self.assertTrue(any("接口方向" in m for m in r["missing"]))
        r = run("case-11c.json")
        self.assertEqual(r["overall_status"], "missing")
        self.assertTrue(any("安装基准" in m for m in r["missing"]))
        # comparison must refuse when baseline is missing
        cmp = compare_cases(load_case(CASES / "case-02.json"), load_case(CASES / "case-11c.json"))
        self.assertFalse(cmp["ok"])
        self.assertTrue(any("安装基准" in x or "缺少基线" in x for x in cmp["reasons"]))

    def test_12_orientation_equivalence_and_translation(self):
        a = run("case-12-rot-m90.json")
        b = run("case-12-rot-270.json")
        t = run("case-12-translated.json")
        moved = run("case-12-board-only-moved.json")
        for r in (a, b, t):
            self.assertEqual(r["overall_status"], "pass")
            self.assertAlmostEqual(r["baseline"]["d"]["nominal"], 0.5)
        self.assertEqual(a["cables"][0]["status"], b["cables"][0]["status"])
        self.assertEqual(a["cables"][0]["front_position"], t["cables"][0]["front_position"])
        # moving only the board while keeping the shell fixed changes d and result
        self.assertAlmostEqual(moved["baseline"]["d"]["nominal"], 5.5)
        self.assertEqual(moved["overall_status"], "blocked")

    def test_13_unsupported(self):
        for name in ("case-13a.json", "case-13b.json", "case-13c.json"):
            r = run(name)
            self.assertEqual(r["overall_status"], "unsupported", name)
            self.assertTrue(r["unsupported"], name)


if __name__ == "__main__":
    unittest.main()
