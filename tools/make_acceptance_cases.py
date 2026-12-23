"""Generate the 13 hand-calculated acceptance cases under cases/acceptance/.

Run from the repository root:  python tools/make_acceptance_cases.py
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "cases" / "acceptance"


def base() -> dict:
    return {
        "schema": "usbc-fit-case/v1",
        "name": "",
        "description": "",
        "units": "mm",
        "assembly": {
            "d": 0.50,
            "wall": {"type": "flat", "thickness": 1.20},
            "opening": {
                "shape": "rect",
                "width": 10.00,
                "height": 4.20,
                "offset_x": 0.10,
                "offset_y": 0.05,
            },
            "target_clearance": 0.10,
        },
        "connector": {
            "plug_style": "straight",
            "mouth_width": 8.94,
            "mouth_height": 3.16,
        },
        "metal_head": {"width": 8.30, "height": 2.40},
        "cables": [],
    }


def cable(cid: str, s, width: float, height: float) -> dict:
    return {
        "id": cid,
        "s": s,
        "shield": {"segments": [{"from": 0.0, "to": None, "width": width, "height": height}]},
    }


CABLES = {
    "thin": cable("细线", 0.25, 9.40, 3.70),
    "wideA": cable("宽线A", 0.80, 11.00, 4.80),
    "wideB": cable("宽线B", 0.25, 11.00, 4.80),
    "tolerance": cable("宽线（公差）", {"nominal": 0.51, "tol": 0.03}, 11.00, 4.80),
}

CASES: list[tuple[str, dict]] = []


def add(filename: str, name: str, desc: str, mutate) -> None:
    c = base()
    c["name"] = name
    c["description"] = desc
    mutate(c)
    CASES.append((filename, c))


def c01(c):
    c["cables"] = [copy.deepcopy(CABLES["thin"])]


add("case-01.json", "01 细线", "细线护套进入 0.25 mm，双向余量 0.20 mm，达到目标。", c01)


def c02(c):
    c["cables"] = [copy.deepcopy(CABLES["wideA"])]


add("case-02.json", "02 宽线 A", "宽护套停在壳外 0.30 mm，无需进入孔口；母座与金属头均满足目标。", c02)


def c03(c):
    c["cables"] = [copy.deepcopy(CABLES["wideB"])]


add("case-03.json", "03 宽线 B", "同一宽护套需进入 0.25 mm，水平余量 -0.60、竖直 -0.35，受阻。", c03)


def c04(c):
    c["cables"] = [copy.deepcopy(CABLES["wideB"])]
    c["assembly"]["opening"]["width"] = 11.40
    c["assembly"]["opening"]["height"] = 5.10


add("case-04.json", "04 双向改孔", "孔改为 11.40 × 5.10 后双向余量均为 0.10，仅名义模型达标。", c04)


def c05(c):
    c["cables"] = [copy.deepcopy(CABLES["wideB"])]
    c["assembly"]["opening"]["width"] = 11.40


add("case-05.json", "05 仅加宽孔", "只把孔宽加到 11.40，水平 0.10 但竖直仍 -0.35，不得报通过。", c05)


def c06a(c):
    c["cables"] = [copy.deepcopy(CABLES["wideA"])]
    c["assembly"]["d"] = 0.95


add("case-06a.json", "06 改板复查（母座后退 0.45）", "固定外壳与线 A，母座后退到 d=0.95 后护套需进入 0.15 mm，受阻。", c06a)


def c06b(c):
    c["cables"] = [copy.deepcopy(CABLES["wideA"])]


add("case-06b.json", "06 改板复查（还原 d=0.50）", "还原内缩量后恢复 02 的结果。", c06b)


def c07(c):
    seg = copy.deepcopy(CABLES["wideB"])
    seg["shield"]["segments"] = [
        {"from": 0.0, "to": 0.40, "width": 9.40, "height": 3.70},
        {"from": 0.40, "to": None, "width": 11.00, "height": 4.80},
    ]
    c["cables"] = [seg]


add("case-07.json", "07 分段护套", "前 0.40 段窄、后段宽；仅窄段进入 0.25 mm，宽段仍在壳外 0.15 mm。", c07)


def c08(c):
    c["cables"] = [copy.deepcopy(CABLES["tolerance"])]
    c["assembly"]["d"] = {"nominal": 0.50, "tol": 0.05}


add("case-08.json", "08 公差临界", "d=0.50±0.05、s=0.51±0.03，d−s 跨越 0，必须给待复核。", c08)


def c09(c):
    c["cables"] = [copy.deepcopy(CABLES["wideA"])]
    c["assembly"]["opening"]["width"] = 9.00


add("case-09.json", "09 母座先挡", "孔宽减至 9.00，母座水平余量 -0.07，先报告母座与壳壁冲突。", c09)


def c10_mut(c):
    cc = copy.deepcopy(CABLES["wideA"])
    cc["s"] = 0.50
    c["cables"] = [cc]


add("case-10.json", "10 轴向接触", "d=s=0.50，护套前缘与壳外表面齐平，零轴向余量待复核。", c10_mut)


def c11a(c):
    cc = copy.deepcopy(CABLES["thin"])
    del cc["s"]
    c["cables"] = [cc]


add("case-11a.json", "11a 缺 s", "删除 s，应精确指出缺项，不能判断整机适配。", c11a)


def c11b(c):
    c["cables"] = [copy.deepcopy(CABLES["thin"])]
    del c["connector"]["plug_style"]


add("case-11b.json", "11b 缺接口方向", "删除接口方向字段，应精确指出缺项。", c11b)


def c11c(c):
    c["cables"] = [copy.deepcopy(CABLES["thin"])]
    del c["assembly"]["d"]


add("case-11c.json", "11c 缺安装基准", "删除 d 且无 board 基准，应指出缺少安装基准，并禁止改版对比。", c11c)


def board_case(rotation: float, tx: float = 0.0, ty: float = 0.0, move_shell: bool = True) -> dict:
    c = base()
    c["assembly"].pop("d")
    c["name"] = "12 方向与平移"
    c["cables"] = [copy.deepcopy(CABLES["wideA"])]
    c["board"] = {
        "pcb": "PCB1",
        "outline": {"type": "rect", "x": -15.0 + tx, "y": -10.0 + ty, "width": 30.0, "height": 20.0},
        "connector": {
            "ref": "J1",
            "x": 0.0 + tx,
            "y": 0.0 + ty,
            "rotation_deg": rotation,
            "side": "top",
            "mouth_offset_local": [0.0, -4.975],
            "facing_local": [0.0, -1.0],
        },
        "shell_outer_surface": {
            "point": [-5.475 + (tx if move_shell else 0.0), 0.0 + (ty if move_shell else 0.0)],
            "outward_normal": [-1.0, 0.0],
        },
    }
    c["description"] = "board 坐标下 -90° 与 270° 等价；整体平移后相对结果不变；仅移动板而保留壳位置必须重算。"
    return c


CASES.append(("case-12-rot-m90.json", board_case(-90.0)))
CASES.append(("case-12-rot-270.json", board_case(270.0)))
CASES.append(("case-12-translated.json", board_case(-90.0, 100.0, 50.0)))
CASES.append(("case-12-board-only-moved.json", board_case(-90.0, 5.0, 0.0, move_shell=False)))


def c13a(c):
    c["cables"] = [copy.deepcopy(CABLES["thin"])]
    c["assembly"]["opening"]["shape"] = "rounded_rect"


add("case-13a.json", "13a 圆角孔", "圆角孔超出首版矩形通孔范围，必须明确提示不支持。", c13a)


def c13b(c):
    c["cables"] = [copy.deepcopy(CABLES["thin"])]
    c["connector"]["plug_style"] = "right_angle"


add("case-13b.json", "13b 弯头线", "弯头线超出首版直头直插范围。", c13b)


def c13c(c):
    c["cables"] = [copy.deepcopy(CABLES["thin"])]
    c["assembly"]["wall"]["type"] = "sloped"


add("case-13c.json", "13c 斜壁", "斜壁超出首版平直壳壁范围。", c13c)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, case in CASES:
        path = OUT / filename
        path.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
