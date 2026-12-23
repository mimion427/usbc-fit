"""Generate the three demonstration cases under cases/demo/.

Run from the repository root:  python tools/make_demo_cases.py
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "cases" / "demo"

THIN = {"id": "细线", "s": 0.25, "shield": {"segments": [{"from": 0.0, "to": None, "width": 9.40, "height": 3.70}]}}
WIDE_A = {"id": "宽线A", "s": 0.80, "shield": {"segments": [{"from": 0.0, "to": None, "width": 11.00, "height": 4.80}]}}
WIDE_B = {"id": "宽线B", "s": 0.25, "shield": {"segments": [{"from": 0.0, "to": None, "width": 11.00, "height": 4.80}]}}
TOL = {"id": "宽线A（s 公差）", "s": {"nominal": 0.51, "tol": 0.03}, "shield": {"segments": [{"from": 0.0, "to": None, "width": 11.00, "height": 4.80}]}}

SHELL_POINT = [-1.308, 11.43]
SHELL_NORMAL = [-1.0, 0.0]


def base(project: str, *, shell: bool = True, name: str = "", description: str = "") -> dict:
    c = {
        "schema": "usbc-fit-case/v1",
        "name": name,
        "description": description,
        "units": "mm",
        "assembly": {
            "wall": {"type": "flat", "thickness": 1.20},
            "opening": {"shape": "rect", "width": 10.00, "height": 4.20, "offset_x": 0.10, "offset_y": 0.05},
            "target_clearance": 0.10,
        },
        "connector": {"plug_style": "straight", "mouth_width": 8.94, "mouth_height": 3.16},
        "metal_head": {"width": 8.30, "height": 2.40},
        "cables": [],
        "board": {
            "project": project,
            "pcb": "PCB1",
            "ref": "USB1",
            "layout": "static",
            "connector": {
                "mouth_offset_local": [0.0, -4.975],
                "facing_local": [0.0, -1.0],
            },
        },
    }
    if shell:
        c["board"]["shell_outer_surface"] = {"point": SHELL_POINT, "outward_normal": SHELL_NORMAL}
    return c


CASES: list[tuple[str, dict]] = []


def add(filename: str, case: dict) -> None:
    CASES.append((filename, case))


# --- Demo 1: swap three cables on the same fixed shell ---------------------
c = base("../../examples/board-rev-a", name="演示 1 换线：同一外壳三根线",
         description="同一块侧向 USB-C 板、同一外壳，固定 d=0.50 mm；比较细线、宽线 A、宽线 B。")
c["cables"] = [copy.deepcopy(THIN), copy.deepcopy(WIDE_A), copy.deepcopy(WIDE_B)]
add("demo1-swap-lines.json", c)

# --- Demo 2: adjust the opening after using wide B --------------------------
c = base("../../examples/board-rev-a", name="演示 2a 只加宽孔",
         description="沿用宽线 B，仅把孔宽改为 11.40 mm；竖直方向仍会卡住。")
c["cables"] = [copy.deepcopy(WIDE_B)]
c["assembly"]["opening"]["width"] = 11.40
add("demo2-width-only.json", c)

c = base("../../examples/board-rev-a", name="演示 2b 双向改孔",
         description="沿用宽线 B，把孔改为 11.40 × 5.10 mm；名义模型双向余量各 0.10 mm。")
c["cables"] = [copy.deepcopy(WIDE_B)]
c["assembly"]["opening"]["width"] = 11.40
c["assembly"]["opening"]["height"] = 5.10
add("demo2-both-axes.json", c)

# --- Demo 3: board revision with the same assembly baseline -----------------
c = base("../../examples/board-rev-a", name="演示 3a 改版前（board-rev-a）",
         description="board-rev-a：USB1 在距左边 4.167 mm 处；该线护套停在壳外 0.30 mm。")
c["cables"] = [copy.deepcopy(WIDE_A)]
add("demo3-rev-a.json", c)

c = base("../../examples/board-rev-b", name="演示 3b 改版后（board-rev-b）",
         description="board-rev-b：USB1 向内移动 0.45 mm；保持同一外壳后护套需进入 0.15 mm，受阻。")
c["cables"] = [copy.deepcopy(WIDE_A)]
add("demo3-rev-b.json", c)

# --- Extra checks stated in the plan: tolerance, missing baseline ------------
c = base("../../examples/board-rev-a", name="演示 3c 公差临界",
         description="d=0.50±0.05、s=0.51±0.03：d−s 跨越 0，必须给待复核，不能只按名义值报通过。")
c["cables"] = [copy.deepcopy(TOL)]
c["assembly"]["d"] = {"nominal": 0.50, "tol": 0.05}
add("demo3-tolerance.json", c)

c = base("../../examples/board-rev-a", shell=False, name="演示 3d 缺安装基准",
         description="删除外壳基准且不提供 d：应精确指出缺安装基准，并禁止自动改版对比。")
c["cables"] = [copy.deepcopy(WIDE_A)]
add("demo3-missing-baseline.json", c)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, case in CASES:
        path = OUT / filename
        path.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
