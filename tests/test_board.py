"""Board-frame edge cases: direction, rotation, translation, invalid input."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from usbc_fit.engine import evaluate  # noqa: E402
from usbc_fit.model import load_case  # noqa: E402

CASES = ROOT / "cases" / "acceptance"


class BoardDirectionTest(unittest.TestCase):
    def _base(self) -> dict:
        return load_case(CASES / "case-12-rot-m90.json")

    def test_missing_facing_local_is_reported(self):
        case = self._base()
        del case["board"]["connector"]["facing_local"]
        r = evaluate(case)
        self.assertEqual(r["overall_status"], "missing")
        self.assertTrue(any("接口方向" in m or "facing_local" in m for m in r["missing"]), r["missing"])

    def test_missing_shell_surface_without_d_is_reported(self):
        case = self._base()
        del case["board"]["shell_outer_surface"]
        r = evaluate(case)
        self.assertEqual(r["overall_status"], "missing")
        self.assertTrue(any("安装基准" in m for m in r["missing"]))

    def test_facing_not_collinear_with_normal_is_unsupported(self):
        case = self._base()
        # rotation 180 turns the local facing (0,-1) to (0,1), normal is (-1,0)
        case["board"]["connector"]["rotation_deg"] = 180.0
        r = evaluate(case)
        self.assertEqual(r["overall_status"], "unsupported")
        self.assertTrue(any("朝向" in m or "法向" in m for m in r["unsupported"]), r["unsupported"])

    def test_rotation_270_and_minus_90_are_equivalent(self):
        a = evaluate(load_case(CASES / "case-12-rot-m90.json"))
        b = evaluate(load_case(CASES / "case-12-rot-270.json"))
        self.assertEqual(a["overall_status"], b["overall_status"])
        self.assertEqual(a["baseline"]["d"], b["baseline"]["d"])
        self.assertEqual(a["cables"][0]["front_position"], b["cables"][0]["front_position"])

    def test_polygon_outline_accepted(self):
        case = self._base()
        case["board"]["outline"] = {
            "type": "polygon",
            "points": [[-15, -10], [15, -10], [15, 10], [-15, 10]],
        }
        r = evaluate(case)
        self.assertEqual(r["overall_status"], "pass")

    def test_outline_rounded_keyword_not_silently_ignored(self):
        # Rounded rectangular board is in scope (straight edges), but a rounded
        # hole is not.  This guards that the keyword belongs to the opening.
        case = load_case(CASES / "case-13a.json")
        self.assertEqual(case["assembly"]["opening"]["shape"], "rounded_rect")
        r = evaluate(case)
        self.assertEqual(r["overall_status"], "unsupported")

    def test_invalid_dimension_is_reported(self):
        case = self._base()
        case["assembly"]["opening"]["width"] = {"tol": 0.1}  # missing nominal
        r = evaluate(case)
        self.assertEqual(r["overall_status"], "invalid")
        self.assertTrue(r["invalid"])


if __name__ == "__main__":
    unittest.main()
