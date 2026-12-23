"""Read PCB outline / connector placement from JLCEDA Pro projects.

Two layouts are supported:

* ``static`` (default) — parse ``.epcb2`` source text directly; no editor
  needed, works offline, read-only.
* ``cli`` — open the project with ``lceda-pro open --headless`` and read
  through the official editor API, then close the session.  Requires
  JLCEDA Pro 4.1.70+ and a running desktop client.

Only the data needed to place a connector relative to the board edge is
extracted.  Nothing is ever written back to the project.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .lceda import LcedaError, read_pcb_via_cli

_MIL_TO_MM = 0.0254
_USB_C_PATTERNS = [
    (re.compile(r"type[\s\-_]?c", re.I), "名称含 TYPE-C"),
    (re.compile(r"usb[\s\-_]?c", re.I), "名称含 USB-C"),
    (re.compile(r"usb\s*连接器|usb连接器", re.I), "名称含 USB 连接器"),
    (re.compile(r"\b16\s*pin\b.*c\b|c\b.*\b16\s*pin", re.I), "名称含 16PIN 接口"),
    (re.compile(r"^C2765186$", re.I), "料号 C2765186"),
]


def locate_project(path: str | Path) -> tuple[Path, Path]:
    """Return ``(eprj3_index_file, project_root)`` for a folder project."""
    p = Path(path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"工程路径不存在：{p}")
    if p.is_dir():
        if p.suffix == ".eprj3":
            raise FileNotFoundError(f"工程索引文件无效：{p}")
        index = p / f"{p.name}.eprj3"
        if not index.exists():
            candidates = sorted(p.glob("*.eprj3"))
            if not candidates:
                raise FileNotFoundError(f"目录中没有 .eprj3 工程索引：{p}")
            index = candidates[0]
        return index, p
    if p.suffix != ".eprj3":
        raise ValueError(f"需要含 .eprj3 的工程目录或索引文件，收到：{p}")
    parent = p.parent
    if parent.name == p.stem:
        root = parent
    else:
        root = parent
    return p, root


def _to_mm(v: float, unit: str) -> float:
    return v if unit == "mm" else v * _MIL_TO_MM


def _iter_records(file_path: Path):
    """Yield ``(lineno, header, data)`` for each JSON record line."""
    with file_path.open("r", encoding="utf-8-sig", errors="replace") as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.strip()
            if not line or "||" not in line:
                continue
            head, rest = line.split("||", 1)
            try:
                h = json.loads(head)
            except json.JSONDecodeError:
                continue
            body = rest.rstrip("|").strip()
            try:
                d = json.loads(body) if body else {}
            except json.JSONDecodeError:
                continue
            yield lineno, h, d


def _parse_outline_path(path, unit: str, ox_mm: float, oy_mm: float) -> dict:
    if not isinstance(path, (list, tuple)) or not path:
        raise ValueError("板框路径为空或格式未知")
    kind = path[0]
    corner_radius = 0.0
    if kind == "R":
        if len(path) < 7:
            raise ValueError(f"矩形板框字段不足：{path!r}")
        x, y, w, h = (float(v) for v in path[1:5])
        angle = float(path[5])
        radius = float(path[6])
        if abs(angle % 360.0) > 1e-9:
            raise ValueError(f"仅支持不旋转的矩形板框（angle={angle}）")
        if w <= 0 or h <= 0:
            raise ValueError("板框宽高必须为正")
        # In the .epcb2 R-path, (x, y) is the top-left; height extends downward.
        corners = [(x, y), (x + w, y), (x + w, y - h), (x, y - h)]
        corner_radius = _to_mm(radius, unit)
        out_type = "rect"
    elif kind == "L":
        nums = []
        for v in path[1:]:
            if isinstance(v, str):
                continue
            nums.append(float(v))
        if len(nums) < 6 or len(nums) % 2:
            raise ValueError("多边形板框点列无效")
        corners = [(nums[i], nums[i + 1]) for i in range(0, len(nums), 2)]
        out_type = "polygon"
    else:
        raise ValueError(f"不支持的板框路径类型：{kind!r}（首版支持 R/L）")
    pts = [
        [round(_to_mm(px, unit) - ox_mm, 6), round(_to_mm(py, unit) - oy_mm, 6)]
        for px, py in corners
    ]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return {
        "type": out_type,
        "points_mm": pts,
        "bbox_mm": [round(min(xs), 6), round(min(ys), 6), round(max(xs), 6), round(max(ys), 6)],
        "width_mm": round(max(xs) - min(xs), 6),
        "height_mm": round(max(ys) - min(ys), 6),
        "corner_radius_mm": round(corner_radius, 6),
    }


def _match_usb_c(comp: dict) -> list[str]:
    hay = " | ".join(
        str(comp.get(k) or "")
        for k in ("device", "footprint", "manufacturer_part", "supplier_part", "lcsc_part_name")
    )
    reasons = []
    for pat, label in _USB_C_PATTERNS:
        if pat.search(hay):
            reasons.append(label)
    return reasons


def _edge_distances(outline: dict | None, x: float, y: float) -> dict | None:
    if not outline:
        return None
    minx, miny, maxx, maxy = outline["bbox_mm"]
    return {
        "left_mm": round(x - minx, 3),
        "right_mm": round(maxx - x, 3),
        "bottom_mm": round(y - miny, 3),
        "top_mm": round(maxy - y, 3),
        "inside": bool(minx - 1e-9 <= x <= maxx + 1e-9 and miny - 1e-9 <= y <= maxy + 1e-9),
    }


def _build_result(
    *,
    project_root: Path,
    method: str,
    pcb_name: str,
    pcb_uuid: str | None,
    unit: str,
    comps: list[dict],
    outline_records: list[dict],
    ref: str | None,
    extra_notes: list[str] | None = None,
) -> dict:
    notes = list(extra_notes or [])
    # outline: prefer explicit BOARD_OUTLINE record
    outline = None
    outline_error = None
    if outline_records:
        preferred = [r for r in outline_records if r.get("polyType") == "BOARD_OUTLINE"] or outline_records
        rec = preferred[0]
        if len(outline_records) > 1:
            notes.append(f"检测到 {len(outline_records)} 条 layer 11 板框路径，已按编号读取第一条；请核对。")
        if rec.get("error"):
            outline_error = rec["error"]
        elif rec.get("outline"):
            outline = rec["outline"]
    else:
        notes.append("未找到 layer 11 板框路径；无法计算器件到板边的距离。")

    candidates = []
    for c in comps:
        reasons = c.get("match_reasons") or []
        if reasons:
            candidates.append(c)

    selected = None
    if ref:
        hit = next((c for c in comps if c.get("ref") == ref), None)
        if hit is None:
            return {
                "schema": "usbc-fit-inspect/v1",
                "ok": False,
                "method": method,
                "project": str(project_root),
                "pcb": pcb_name,
                "error": f"未找到位号 {ref!r}；可用的候选接口位号："
                + (", ".join(str(c.get("ref")) for c in candidates) or "无"),
                "available_pcbs": [],
                "candidates": candidates,
            }
        selected = hit
        if not hit.get("match_reasons"):
            notes.append(f"位号 {ref} 的名称未匹配到常见 USB-C 关键词，结果需人工确认。")
    elif len(candidates) == 1:
        selected = candidates[0]
    elif len(candidates) > 1:
        notes.append(f"发现 {len(candidates)} 个候选接口，请用 --ref 指定位号确认。")
    else:
        notes.append("未按名称匹配到 USB-C 接口；请用 --ref 指定位号。")

    result = {
        "schema": "usbc-fit-inspect/v1",
        "ok": True,
        "method": method,
        "project": str(project_root),
        "pcb": pcb_name,
        "pcb_uuid": pcb_uuid,
        "units": "mm",
        "source_units": unit,
        "outline": outline,
        "outline_error": outline_error,
        "component_count": len(comps),
        "candidates": candidates,
        "selected": selected,
        "ref": selected.get("ref") if selected else None,
        "notes": notes,
    }
    if selected and outline:
        result["edge_distances"] = _edge_distances(outline, selected["x_mm"], selected["y_mm"])
        result["edge_distances"]["note"] = (
            "到板框外接矩形的轴向距离；实际装配前请结合器件图纸与封装原点确认母座口方向。"
        )
    return result


# ---------------------------------------------------------------------------
# static layout
# ---------------------------------------------------------------------------

def _parse_epcb2_static(file_path: Path) -> dict:
    docs: list[dict] = []
    cur: dict | None = None
    for lineno, h, d in _iter_records(file_path):
        t = h.get("type")
        if t == "DOCHEAD":
            cur = {
                "docType": d.get("docType"),
                "uuid": d.get("uuid"),
                "title": None,
                "lineno": lineno,
                "attributes": {},
                "canvas": None,
                "components": {},
                "attrs": {},
                "outlines": [],
            }
            docs.append(cur)
            continue
        if cur is None:
            continue
        if t == "META":
            if cur["title"] is None:
                cur["title"] = d.get("title")
            if cur["docType"] == "DEVICE" and not cur["attributes"]:
                cur["attributes"] = d.get("attributes") or {}
            continue
        if cur["docType"] != "PCB":
            continue
        if t == "CANVAS":
            cur["canvas"] = d
        elif t == "COMPONENT":
            cur["components"][h.get("id")] = d
        elif t == "ATTR":
            parent = d.get("parentId")
            if parent:
                cur["attrs"].setdefault(parent, {})[d.get("key")] = d.get("value")
        elif t == "POLY":
            if d.get("layerId") == 11:
                cur["outlines"].append({"id": h.get("id"), **d})

    pcb_docs = [x for x in docs if x["docType"] == "PCB"]
    if not pcb_docs:
        raise ValueError(f"{file_path} 中没有 PCB 文档记录")
    pcb = pcb_docs[0]
    footprint_docs = {x["uuid"]: x for x in docs if x["docType"] == "FOOTPRINT" and x["uuid"]}
    device_docs = {x["uuid"]: x for x in docs if x["docType"] == "DEVICE" and x["uuid"]}

    canvas = pcb.get("canvas") or {}
    unit = canvas.get("unit") or "mil"
    ox_mm = _to_mm(float(canvas.get("originX") or 0.0), unit)
    oy_mm = _to_mm(float(canvas.get("originY") or 0.0), unit)

    comps: list[dict] = []
    for cid, cdata in pcb["components"].items():
        a = pcb["attrs"].get(cid, {})
        ref = a.get("Designator")
        if not ref:
            continue
        fp_uuid = a.get("Footprint")
        dev_uuid = a.get("Device")
        fp_doc = footprint_docs.get(fp_uuid) if fp_uuid else None
        dev_doc = device_docs.get(dev_uuid) if dev_uuid else None
        dev_attrs = (dev_doc or {}).get("attributes") or {}
        try:
            x = _to_mm(float(cdata.get("x", 0.0)), unit) - ox_mm
            y = _to_mm(float(cdata.get("y", 0.0)), unit) - oy_mm
        except (TypeError, ValueError):
            continue
        layer = cdata.get("layerId")
        comp = {
            "ref": ref,
            "x_mm": round(x, 6),
            "y_mm": round(y, 6),
            "x_raw_mm": round(_to_mm(float(cdata.get("x", 0.0)), unit), 6),
            "y_raw_mm": round(_to_mm(float(cdata.get("y", 0.0)), unit), 6),
            "rotation_deg": round(float(cdata.get("angle", 0.0) or 0.0), 6),
            "side": "top" if layer == 1 else ("bottom" if layer == 2 else f"layer-{layer}"),
            "layer": layer,
            "footprint": (fp_doc or {}).get("title"),
            "device": (dev_doc or {}).get("title"),
            "manufacturer": dev_attrs.get("Manufacturer"),
            "manufacturer_part": dev_attrs.get("Manufacturer Part"),
            "supplier": dev_attrs.get("Supplier"),
            "supplier_part": dev_attrs.get("Supplier Part"),
            "lcsc_part_name": dev_attrs.get("LCSC Part Name"),
        }
        comp["match_reasons"] = _match_usb_c(comp)
        comps.append(comp)

    outline_records = []
    for o in pcb["outlines"]:
        rec = {"id": o.get("id"), "polyType": o.get("polyType")}
        try:
            rec["outline"] = _parse_outline_path(o.get("path"), unit, ox_mm, oy_mm)
        except ValueError as exc:
            rec["error"] = str(exc)
        outline_records.append(rec)

    return {
        "name": pcb.get("title") or file_path.stem,
        "uuid": pcb.get("uuid"),
        "unit": unit,
        "comps": comps,
        "outlines": outline_records,
    }


def _list_static_pcbs(project_root: Path) -> list[Path]:
    pcb_dir = project_root / "pcb"
    if pcb_dir.is_dir():
        files = sorted(pcb_dir.glob("*.epcb2"))
    else:
        files = sorted(project_root.glob("*.epcb2"))
    return files


def inspect_project(
    project: str | Path,
    *,
    pcb: str | None = None,
    ref: str | None = None,
    layout: str = "static",
    lceda: str | None = None,
) -> dict:
    """Inspect a project and return a JSON-serialisable summary."""
    index, root = locate_project(project)
    if layout == "cli":
        return _inspect_cli(index, root, pcb=pcb, ref=ref, lceda=lceda)
    return _inspect_static(root, pcb=pcb, ref=ref)


def _inspect_static(root: Path, *, pcb: str | None, ref: str | None) -> dict:
    files = _list_static_pcbs(root)
    if not files:
        return {
            "schema": "usbc-fit-inspect/v1",
            "ok": False,
            "method": "static",
            "project": str(root),
            "error": "工程中没有找到 pcb/*.epcb2 文件",
        }
    parsed = []
    for f in files:
        try:
            parsed.append((f, _parse_epcb2_static(f)))
        except Exception as exc:  # noqa: BLE001 - report per-file error
            parsed.append((f, {"name": f.stem, "error": str(exc)}))
    available = [{"name": p["name"], "uuid": p.get("uuid"), "file": str(f)} for f, p in parsed]

    chosen = None
    if pcb:
        for f, p in parsed:
            if p.get("name") == pcb or f.stem == pcb:
                chosen = (f, p)
                break
        if chosen is None:
            names = ", ".join(x["name"] for x in available)
            return {
                "schema": "usbc-fit-inspect/v1",
                "ok": False,
                "method": "static",
                "project": str(root),
                "error": f"找不到 PCB {pcb!r}；可选：{names}",
                "available_pcbs": available,
            }
    elif len(parsed) == 1:
        chosen = parsed[0]
    else:
        return {
            "schema": "usbc-fit-inspect/v1",
            "ok": True,
            "method": "static",
            "project": str(root),
            "needs_selection": True,
            "message": f"工程中有 {len(parsed)} 个 PCB 文档，请用 --pcb 指定目标；不能自动猜选。",
            "available_pcbs": available,
            "candidates": [],
            "selected": None,
        }
    f, p = chosen
    if p.get("error"):
        return {
            "schema": "usbc-fit-inspect/v1",
            "ok": False,
            "method": "static",
            "project": str(root),
            "error": f"读取 {f.name} 失败：{p['error']}",
            "available_pcbs": available,
        }
    result = _build_result(
        project_root=root,
        method="static",
        pcb_name=p["name"],
        pcb_uuid=p.get("uuid"),
        unit=p["unit"],
        comps=p["comps"],
        outline_records=p["outlines"],
        ref=ref,
    )
    result["available_pcbs"] = available
    result["source_file"] = str(f)
    result["notes"] = result.get("notes", []) + [
        "static 模式直接解析 .epcb2；坐标已按 CANVAS.originX/originY 换算为 mm。"
    ]
    return result


def _inspect_cli(index: Path, root: Path, *, pcb: str | None, ref: str | None, lceda: str | None) -> dict:
    try:
        from .lceda import LcedaSession, find_lceda

        exe = find_lceda(lceda)
        with LcedaSession(exe, index) as sess:
            val = sess.invoke(_wait_js(), 180000)
            pcbs = val.get("pcbs", [])
            available = [{"name": p.get("name"), "uuid": p.get("uuid")} for p in pcbs]
            chosen = None
            if pcb:
                chosen = next((p for p in pcbs if p.get("name") == pcb), None)
                if chosen is None:
                    names = ", ".join(str(p.get("name")) for p in pcbs)
                    return {
                        "schema": "usbc-fit-inspect/v1",
                        "ok": False,
                        "method": "lceda-cli",
                        "project": str(root),
                        "error": f"找不到 PCB {pcb!r}；可选：{names}",
                        "available_pcbs": available,
                    }
            elif len(pcbs) == 1:
                chosen = pcbs[0]
            elif len(pcbs) > 1:
                return {
                    "schema": "usbc-fit-inspect/v1",
                    "ok": True,
                    "method": "lceda-cli",
                    "project": str(root),
                    "needs_selection": True,
                    "message": f"工程中有 {len(pcbs)} 个 PCB 文档，请用 --pcb 指定目标；不能自动猜选。",
                    "available_pcbs": available,
                    "candidates": [],
                    "selected": None,
                    "notes": ["注意：该工程中存在多份 PCB，且部分文档未挂在板子节点下。"],
                }
            else:
                return {
                    "schema": "usbc-fit-inspect/v1",
                    "ok": False,
                    "method": "lceda-cli",
                    "project": str(root),
                    "error": "工程中没有可用的 PCB 文档",
                    "available_pcbs": available,
                }
            # unit comes from static source if available
            unit = _unit_from_static(root, chosen["name"])
            raw = sess.invoke(_read_js(chosen["uuid"]), 120000)
    except (LcedaError, OSError, ValueError) as exc:
        return {
            "schema": "usbc-fit-inspect/v1",
            "ok": False,
            "method": "lceda-cli",
            "project": str(root),
            "error": str(exc),
        }

    comps = []
    for c in raw.get("comps", []):
        if not c.get("ref"):
            continue
        try:
            x = _to_mm(float(c.get("x")), unit)
            y = _to_mm(float(c.get("y")), unit)
            rot = float(c.get("rotation_deg") or 0.0)
        except (TypeError, ValueError):
            continue
        rot = round((rot + 180.0) % 360.0 - 180.0, 6)
        layer = c.get("layer")
        comp = {
            "ref": c["ref"],
            "x_mm": round(x, 6),
            "y_mm": round(y, 6),
            "rotation_deg": rot,
            "side": "top" if layer == 1 else ("bottom" if layer == 2 else f"layer-{layer}"),
            "layer": layer,
            "footprint": c.get("footprint"),
            "device": c.get("device"),
            "manufacturer": c.get("manufacturer"),
            "manufacturer_part": c.get("manufacturer_part"),
            "supplier": c.get("supplier"),
            "supplier_part": c.get("supplier_part"),
            "lcsc_part_name": None,
        }
        comp["match_reasons"] = _match_usb_c(comp)
        comps.append(comp)

    outline_records = []
    for o in raw.get("outlines", []):
        rec = {"id": o.get("id")}
        try:
            rec["outline"] = _parse_outline_path(o.get("path"), unit, 0.0, 0.0)
        except ValueError as exc:
            rec["error"] = str(exc)
        outline_records.append(rec)

    result = _build_result(
        project_root=root,
        method="lceda-cli",
        pcb_name=raw.get("pcb", {}).get("name") or chosen["name"],
        pcb_uuid=raw.get("pcb", {}).get("uuid") or chosen["uuid"],
        unit=unit,
        comps=comps,
        outline_records=outline_records,
        ref=ref,
        extra_notes=[
            "lceda-cli 模式经 lceda-pro --headless 只读读取，会话已关闭。",
            "CLI 返回的坐标与 .epcb2 一样带画布偏移；板框与器件使用同一坐标系。",
        ],
    )
    result["available_pcbs"] = available
    return result


def _unit_from_static(root: Path, pcb_name: str) -> str:
    pcb_dir = root / "pcb"
    files = sorted(pcb_dir.glob("*.epcb2")) if pcb_dir.is_dir() else []
    target = None
    for f in files:
        if f.stem == pcb_name:
            target = f
            break
    if target is None:
        return "mil"
    doc_type = None
    for _ln, h, d in _iter_records(target):
        t = h.get("type")
        if t == "DOCHEAD":
            doc_type = d.get("docType")
            continue
        if doc_type == "PCB" and t == "CANVAS" and d.get("unit"):
            return str(d["unit"])
    return "mil"


def _wait_js() -> str:
    from .lceda import _WAIT_READY_JS

    return _WAIT_READY_JS


def _read_js(uuid: str) -> str:
    from .lceda import _read_pcb_js

    return _read_pcb_js(uuid)


# ---------------------------------------------------------------------------
# development helper
# ---------------------------------------------------------------------------

def read_pcb_document(file_path: str | Path) -> dict:
    """Read one ``.epcb2`` file and return the full component/outline JSON."""
    f = Path(file_path)
    p = _parse_epcb2_static(f)
    return {
        "schema": "usbc-fit-read-pcb/v1",
        "file": str(f),
        "pcb": p["name"],
        "uuid": p["uuid"],
        "unit": p["unit"],
        "outline": p["outlines"][0].get("outline") if p["outlines"] else None,
        "components": p["comps"],
    }


# ---------------------------------------------------------------------------
# case resolution (fill board.connector / board.outline from a project)
# ---------------------------------------------------------------------------

def resolve_case_board(case: dict, base_dir: str | Path) -> dict:
    """Resolve ``board.project`` into concrete connector coordinates and outline.

    The case keeps user-confirmed connector metadata (``mouth_offset_local``,
    ``facing_local``) and the shell plane.  Only values read from the project
    are filled in, plus ``_resolved`` metadata for reports.
    """
    board = case.get("board")
    if not isinstance(board, dict) or "project" not in board:
        return case
    proj = Path(board["project"])
    if not proj.is_absolute():
        proj = Path(base_dir) / proj
    try:
        res = inspect_project(
            proj,
            pcb=board.get("pcb"),
            ref=board.get("ref"),
            layout=board.get("layout", "static"),
            lceda=board.get("lceda"),
        )
    except Exception as exc:  # noqa: BLE001 - surface as validation finding
        case["_resolution_error"] = {"unsupported": False, "message": f"无法读取 board.project：{exc}"}
        return case
    if not res.get("ok"):
        case["_resolution_error"] = {
            "unsupported": False,
            "message": f"无法读取 board.project：{res.get('error') or '未知错误'}",
        }
        return case
    if res.get("needs_selection"):
        case["_resolution_error"] = {
            "unsupported": True,
            "message": res.get("message") or "工程有多个 PCB；请在 board.pcb 指定目标 PCB",
        }
        return case
    sel = res.get("selected")
    if not sel:
        names = ", ".join(str(c.get("ref")) for c in (res.get("candidates") or [])) or "无"
        case["_resolution_error"] = {
            "unsupported": True,
            "message": f"无法唯一确定 USB-C 接口；请在 board.ref 指定位号（候选：{names}）",
        }
        return case
    outline = res.get("outline")
    if outline and outline.get("points_mm"):
        board["outline"] = {
            "type": "polygon",
            "points": outline["points_mm"],
            "corner_radius_mm": outline.get("corner_radius_mm", 0),
        }
    conn = dict(board.get("connector") or {})
    conn.update(
        {
            "x": sel["x_mm"],
            "y": sel["y_mm"],
            "rotation_deg": sel["rotation_deg"],
            "ref": sel["ref"],
        }
    )
    board["connector"] = conn
    board["pcb"] = res.get("pcb")
    board["ref"] = sel["ref"]
    case["_resolved"] = {
        "method": res.get("method"),
        "pcb": res.get("pcb"),
        "ref": sel["ref"],
        "footprint": sel.get("footprint"),
        "device": sel.get("device"),
        "manufacturer": sel.get("manufacturer"),
        "manufacturer_part": sel.get("manufacturer_part"),
        "supplier_part": sel.get("supplier_part"),
        "edge_distances": res.get("edge_distances"),
        "outline": outline,
    }
    return case
