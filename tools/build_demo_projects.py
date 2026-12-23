"""Build the two demo JLCEDA Pro projects under examples/.

The board shell comes from a blank project created for this repository.  The
USB-C footprint/device library records (TYPE-C 16PIN 2MD(073), LCSC C2765186)
come from the Apache-2.0 licensed easyeda/easyeda-viewer RA6E2 sample (see
examples/THIRD_PARTY_NOTICES.md).  Only geometry data used by the checker is
kept; nothing is written back to any upstream file.

Run from the repository root:  python tools/build_demo_projects.py
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "tools" / "demo_assets"
BLANK = ASSETS / "blank_project"
LIB_RECORDS = ASSETS / "usbc_lib_records.txt"
EXAMPLES = ROOT / "examples"

# Board geometry (mm; converted to mil because the blank project uses mil)
BOARD_W_MM = 53.34
BOARD_H_MM = 22.86
CORNER_R_MM = 1.143
CONNECTOR_Y_MM = 11.43
REV_A_CONNECTOR_X_MM = 4.167
REV_B_CONNECTOR_X_MM = 4.617  # moved inwards by 0.45 mm

MIL = 1.0 / 0.0254  # mil per mm


def _read_lines(path: Path) -> list[str]:
    return [line.rstrip("\n") for line in path.open("r", encoding="utf-8") if line.strip()]


def _record(kind: dict, data: dict, ticket: int) -> str:
    h = dict(kind)
    h["ticket"] = ticket
    return json.dumps(h, separators=(",", ":")) + "||" + json.dumps(data, separators=(",", ":")) + "|"


def build_project(target_dir: Path, project_name: str, connector_x_mm: float) -> None:
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(BLANK, target_dir)

    # rename the .eprj3 index file to match the folder name
    old_index = target_dir / "LayerProbe.eprj3"
    new_index = target_dir / f"{project_name}.eprj3"
    if old_index.exists():
        idx = json.loads(old_index.read_text(encoding="utf-8"))
        idx["name"] = project_name
        new_index.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        old_index.unlink()

    lib_lines = _read_lines(LIB_RECORDS)
    pcb_path = target_dir / "pcb" / "PCB1.epcb2"
    lines = _read_lines(pcb_path)

    kept = []
    for line in lines:
        h = json.loads(line.split("||", 1)[0])
        t = h.get("type")
        if t == "POLY":
            d = json.loads(line.split("||", 1)[1].rstrip("|"))
            if d.get("layerId") in (3, 4, 11):
                continue
        if t == "CANVAS":
            d = json.loads(line.split("||", 1)[1].rstrip("|"))
            d["originX"] = 0
            d["originY"] = 0
            line = _record({"type": "CANVAS", "id": h.get("id")}, d, h.get("ticket", 0))
        kept.append(line)

    ticket = 5000
    new_lines = []

    outline = {
        "partitionId": "",
        "groupId": 0,
        "netName": "",
        "layerId": 11,
        "width": 10,
        "path": [
            "R",
            0,
            round(BOARD_H_MM * MIL, 4),
            round(BOARD_W_MM * MIL, 4),
            round(BOARD_H_MM * MIL, 4),
            0,
            round(CORNER_R_MM * MIL, 4),
        ],
        "locked": False,
        "zIndex": -1,
        "polyType": "BOARD_OUTLINE",
    }
    ticket += 1
    new_lines.append(_record({"type": "POLY", "id": "usbc0001a1"}, outline, ticket))

    comp = {
        "partitionId": "",
        "groupId": 0,
        "layerId": 1,
        "x": round(connector_x_mm * MIL, 4),
        "y": round(CONNECTOR_Y_MM * MIL, 4),
        "angle": 270,
        "attrs": {"Unique ID": "gge900", "Reuse Block": "", "Group ID": "", "Channel ID": ""},
        "locked": False,
        "zIndex": -1,
    }
    ticket += 1
    new_lines.append(_record({"type": "COMPONENT", "id": "usbc0001"}, comp, ticket))

    attrs = [
        ("Footprint", "f2a8496ba72e47e0b9f030bafb27ef8e", 60, None, None),
        ("Designator", "USB1", 61, 140, 470),
        ("Device", "be230ada8b444a8f96b529aa0b1fb6bf", 62, None, None),
    ]
    for key, value, zindex, ax, ay in attrs:
        ticket += 1
        data = {
            "partitionId": "",
            "groupID": 0,
            "parentId": "usbc0001",
            "layerId": 3,
            "x": ax,
            "y": ay,
            "key": key,
            "value": value,
            "keyVisible": False,
            "valueVisible": True,
            "fontFamily": "黑体",
            "fontSize": 15,
            "strokeWidth": 6,
            "bold": 0,
            "italic": 0,
            "origin": "LEFT_BOTTOM",
            "angle": -90,
            "reverse": False,
            "expansion": 0,
            "mirror": False,
            "locked": False,
            "zIndex": zindex,
            "specialColor": None,
        }
        new_lines.append(_record({"type": "ATTR", "id": f"usbc0001e{zindex}"}, data, ticket))

    final = lib_lines + kept + new_lines
    pcb_path.write_text("\n".join(final) + "\n", encoding="utf-8")


def main() -> None:
    EXAMPLES.mkdir(parents=True, exist_ok=True)
    build_project(EXAMPLES / "board-rev-a", "board-rev-a", REV_A_CONNECTOR_X_MM)
    build_project(EXAMPLES / "board-rev-b", "board-rev-b", REV_B_CONNECTOR_X_MM)
    for d in ("board-rev-a", "board-rev-b"):
        print("built", EXAMPLES / d)


if __name__ == "__main__":
    main()
