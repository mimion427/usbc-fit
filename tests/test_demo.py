"""Demo projects, board.project resolution and report smoke tests."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from usbc_fit.board import inspect_project, resolve_case_board  # noqa: E402
from usbc_fit.compare import compare_cases  # noqa: E402
from usbc_fit.engine import evaluate  # noqa: E402
from usbc_fit.model import load_case  # noqa: E402
from usbc_fit.report import render_compare_html, render_html  # noqa: E402

DEMO = ROOT / "cases" / "demo"


def ready(name: str) -> dict:
    path = DEMO / name
    case = load_case(path)
    resolve_case_board(case, path.parent)
    return case


class DemoTest(unittest.TestCase):
    def test_inspect_board_rev_a(self):
        r = inspect_project(ROOT / "examples" / "board-rev-a")
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["pcb"], "PCB1")
        self.assertEqual(r["ref"], "USB1")
        sel = r["selected"]
        self.assertAlmostEqual(sel["x_mm"], 4.167, places=3)
        self.assertAlmostEqual(sel["y_mm"], 11.43, places=3)
        self.assertAlmostEqual(sel["rotation_deg"] % 360, 270.0, places=3)
        self.assertEqual(r["outline"]["bbox_mm"], [0.0, 0.0, 53.34, 22.86])
        self.assertAlmostEqual(r["edge_distances"]["left_mm"], 4.167, places=3)
        self.assertIn("TYPE-C", sel["device"] or "")

    def test_inspect_board_rev_b_moved_inwards(self):
        a = inspect_project(ROOT / "examples" / "board-rev-a")["selected"]
        b = inspect_project(ROOT / "examples" / "board-rev-b")["selected"]
        self.assertAlmostEqual(b["x_mm"] - a["x_mm"], 0.45, places=3)

    def test_demo1_three_cables(self):
        r = evaluate(ready("demo1-swap-lines.json"))
        self.assertAlmostEqual(r["baseline"]["d"]["nominal"], 0.5)
        statuses = {c["id"]: c["status"] for c in r["cables"]}
        self.assertEqual(statuses, {"细线": "pass", "宽线A": "pass", "宽线B": "blocked"})
        wide_a = next(c for c in r["cables"] if c["id"] == "宽线A")
        self.assertAlmostEqual(wide_a["front_position"]["nominal"], -0.3)
        self.assertIn("0.3", wide_a["axial"]["label"])

    def test_demo2_width_only_vs_both_axes(self):
        only = evaluate(ready("demo2-width-only.json"))
        both = evaluate(ready("demo2-both-axes.json"))
        self.assertEqual(only["overall_status"], "blocked")
        seg = only["cables"][0]["segments"][0]
        self.assertAlmostEqual(seg["x"]["margin"]["nominal"], 0.1)
        self.assertAlmostEqual(seg["y"]["margin"]["nominal"], -0.35)
        self.assertEqual(both["overall_status"], "pass")
        seg2 = both["cables"][0]["segments"][0]
        self.assertAlmostEqual(seg2["x"]["margin"]["nominal"], 0.1)
        self.assertAlmostEqual(seg2["y"]["margin"]["nominal"], 0.1)

    def test_demo3_revision_compare(self):
        a = ready("demo3-rev-a.json")
        b = ready("demo3-rev-b.json")
        self.assertAlmostEqual(evaluate(a)["baseline"]["d"]["nominal"], 0.5)
        self.assertAlmostEqual(evaluate(b)["baseline"]["d"]["nominal"], 0.95)
        cmp = compare_cases(a, b)
        self.assertTrue(cmp["ok"])
        self.assertEqual(cmp["overall"]["before_status"], "pass")
        self.assertEqual(cmp["overall"]["after_status"], "blocked")
        delta = next(c for c in cmp["changes"] if c["item"] == "d")
        self.assertAlmostEqual(delta["delta"], 0.45)

    def test_demo3_tolerance_and_missing(self):
        tol = evaluate(ready("demo3-tolerance.json"))
        self.assertEqual(tol["overall_status"], "review")
        miss = evaluate(ready("demo3-missing-baseline.json"))
        self.assertEqual(miss["overall_status"], "missing")
        self.assertTrue(any("安装基准" in m for m in miss["missing"]))
        cmp = compare_cases(ready("demo3-rev-a.json"), ready("demo3-missing-baseline.json"))
        self.assertFalse(cmp["ok"])

    def test_multi_pcb_requires_selection(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "two-boards"
            shutil.copytree(ROOT / "examples" / "board-rev-a", root)
            second = root / "pcb" / "PCB2.epcb2"
            text = (root / "pcb" / "PCB1.epcb2").read_text(encoding="utf-8")
            text = text.replace('"title":"PCB1"', '"title":"PCB2"')
            second.write_text(text, encoding="utf-8")
            r = inspect_project(root)
            self.assertTrue(r.get("needs_selection"))
            self.assertEqual({x["name"] for x in r["available_pcbs"]}, {"PCB1", "PCB2"})
            r2 = inspect_project(root, pcb="PCB2")
            self.assertTrue(r2["ok"])
            self.assertEqual(r2["pcb"], "PCB2")

            # A case that references the multi-board project without choosing one
            case = load_case(DEMO / "demo3-rev-a.json")
            case["board"]["project"] = str(root)
            case["board"].pop("pcb", None)
            resolve_case_board(case, DEMO)
            res = evaluate(case)
            self.assertEqual(res["overall_status"], "unsupported")
            self.assertTrue(any("PCB" in m for m in res["unsupported"]))

    def test_html_reports(self):
        case = ready("demo1-swap-lines.json")
        res = evaluate(case)
        html = render_html(res, case)
        self.assertIn("USB-C 插头与外壳开孔适配检查报告", html)
        self.assertIn("<svg", html)
        self.assertIn("宽线B", html)
        self.assertIn("确定受阻", html)
        cmp = compare_cases(ready("demo3-rev-a.json"), ready("demo3-rev-b.json"))
        chtml = render_compare_html(cmp)
        self.assertIn("改版复查对比", chtml)
        self.assertIn("degraded", chtml)


if __name__ == "__main__":
    unittest.main()
