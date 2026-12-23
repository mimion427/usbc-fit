"""Case file loading, validation and board-frame geometry.

A case file is a JSON document with ``schema = "usbc-fit-case/v1"``.
See README.md for the field reference; ``cases/`` contains working examples.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .intervals import Interval, parse_dim

SUPPORTED_SCHEMA = "usbc-fit-case/v1"

# Status codes (kept short and stable for JSON consumers)
ST_PASS = "pass"
ST_INSUFFICIENT = "insufficient"
ST_REVIEW = "review"
ST_BLOCKED = "blocked"
ST_MISSING = "missing"
ST_INVALID = "invalid"
ST_UNSUPPORTED = "unsupported"

STATUS_LABELS = {
    ST_PASS: "满足设定余量",
    ST_INSUFFICIENT: "余量不足（未达目标）",
    ST_REVIEW: "临界待复核",
    ST_BLOCKED: "确定受阻",
    ST_MISSING: "缺数据（待补测）",
    ST_INVALID: "输入有误",
    ST_UNSUPPORTED: "超出支持范围",
}

# Severity order used when aggregating several checks into one status.
_SEVERITY = {
    ST_PASS: 0,
    ST_INSUFFICIENT: 1,
    ST_REVIEW: 2,
    ST_BLOCKED: 3,
    ST_MISSING: 4,
    ST_INVALID: 5,
    ST_UNSUPPORTED: 6,
}


def severity(status: str) -> int:
    return _SEVERITY.get(status, 99)


def worst_status(statuses) -> str:
    out = ST_PASS
    for s in statuses:
        if severity(s) > severity(out):
            out = s
    return out


def load_case(path: str | Path) -> dict:
    p = Path(path)
    with p.open("r", encoding="utf-8-sig") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("case file must contain a JSON object")
    return data


def _get(d, *keys):
    cur = d
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def _vec(value, name, missing, invalid):
    if value is None:
        missing.append(f"缺少 {name}")
        return None
    if not isinstance(value, (list, tuple)) or len(value) != 2 or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) for v in value
    ):
        invalid.append(f"{name} 应为 [x, y] 数值对")
        return None
    return float(value[0]), float(value[1])


def _rot(dx: float, dy: float, deg: float) -> tuple[float, float]:
    """Rotate a local vector by ``deg`` (counter-clockwise, board coordinates)."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return dx * c - dy * s, dx * s + dy * c


def _normalise(v: tuple[float, float]) -> tuple[float, float] | None:
    n = math.hypot(v[0], v[1])
    if n < 1e-12:
        return None
    return v[0] / n, v[1] / n


def board_geometry(case: dict) -> dict | None:
    """Derive the connector mouth point, facing vector and signed d from ``board``.

    Returns ``None`` when the case has no usable board block.
    Raises ``ValueError`` when the board block exists but is inconsistent.
    """
    board = case.get("board")
    if not isinstance(board, dict):
        return None
    conn = board.get("connector")
    surf = board.get("shell_outer_surface")
    if not isinstance(conn, dict) or not isinstance(surf, dict):
        return None
    for key in ("x", "y", "rotation_deg"):
        if key not in conn or isinstance(conn[key], bool) or not isinstance(conn[key], (int, float)):
            raise ValueError(f"board.connector 缺少或无效字段 {key}")
    off = conn.get("mouth_offset_local", [0.0, 0.0])
    facing_local = conn.get("facing_local")
    if not isinstance(off, (list, tuple)) or len(off) != 2:
        raise ValueError("board.connector.mouth_offset_local 应为 [dx, dy]")
    if not isinstance(facing_local, (list, tuple)) or len(facing_local) != 2:
        raise ValueError("board.connector.facing_local 应为 [fx, fy]")
    point = surf.get("point")
    normal = surf.get("outward_normal")
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("board.shell_outer_surface.point 应为 [x, y]")
    if not isinstance(normal, (list, tuple)) or len(normal) != 2:
        raise ValueError("board.shell_outer_surface.outward_normal 应为 [nx, ny]")
    n = _normalise((float(normal[0]), float(normal[1])))
    if n is None:
        raise ValueError("board.shell_outer_surface.outward_normal 不能为零向量")

    rotation = float(conn["rotation_deg"])
    ox, oy = _rot(float(off[0]), float(off[1]), rotation)
    px, py = float(conn["x"]) + ox, float(conn["y"]) + oy
    fx, fy = _rot(float(facing_local[0]), float(facing_local[1]), rotation)
    f = _normalise((fx, fy))
    if f is None:
        raise ValueError("board.connector.facing_local 不能为零向量")

    # Connector mouth must face outwards along the shell surface normal.
    dot = f[0] * n[0] + f[1] * n[1]
    if dot < 0.999:
        raise ValueError(
            "接口朝向与壳外法向不共线或指向不一致："
            f"facing·normal={dot:.4f}（直插需要 1）"
        )

    # Signed distance from the shell outer surface inward to the connector mouth.
    qx, qy = float(point[0]), float(point[1])
    d = -((px - qx) * n[0] + (py - qy) * n[1])
    return {
        "d": Interval(d, d),
        "point": (px, py),
        "facing": f,
        "normal": n,
        "source": "board",
        "ref": conn.get("ref"),
        "pcb": board.get("pcb"),
        "connector_origin": (float(conn["x"]), float(conn["y"])),
    }


def parse_outline(case: dict) -> dict | None:
    """Return ``{"type": "polygon", "points": [...]}`` for the board outline, if given."""
    board = case.get("board")
    if not isinstance(board, dict):
        return None
    outline = board.get("outline")
    if not isinstance(outline, dict):
        return None
    typ = outline.get("type")
    if typ == "rect":
        try:
            x = float(outline["x"])
            y = float(outline["y"])
            w = float(outline["width"])
            h = float(outline["height"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"board.outline 矩形字段无效：{exc}")
        if w <= 0 or h <= 0:
            raise ValueError("board.outline 宽高必须为正")
        return {
            "type": "polygon",
            "points": [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
        }
    if typ == "polygon":
        pts = outline.get("points")
        if not isinstance(pts, (list, tuple)) or len(pts) < 3:
            raise ValueError("board.outline.points 至少需要 3 个点")
        out = []
        for pt in pts:
            if not isinstance(pt, (list, tuple)) or len(pt) != 2:
                raise ValueError("board.outline.points 每项应为 [x, y]")
            out.append((float(pt[0]), float(pt[1])))
        return {"type": "polygon", "points": out}
    raise ValueError(f"board.outline.type 不支持：{typ!r}")


def validate_case(case: dict) -> dict:
    """Collect missing / invalid / unsupported findings without guessing defaults."""
    missing: list[str] = []
    invalid: list[str] = []
    unsupported: list[str] = []
    notes: list[str] = []

    res_err = case.get("_resolution_error")
    if isinstance(res_err, dict):
        msg = str(res_err.get("message") or "无法解析 board.project")
        if res_err.get("unsupported"):
            return {"missing": [], "invalid": [], "unsupported": [msg], "notes": [], "board_geometry": None}
        return {"missing": [msg], "invalid": [], "unsupported": [], "notes": [], "board_geometry": None}

    schema = case.get("schema")
    if schema is None:
        missing.append("缺少文件格式标识（schema）")
    elif schema != SUPPORTED_SCHEMA:
        unsupported.append(f"不支持的案例格式版本：{schema!r}（支持 {SUPPORTED_SCHEMA}）")

    units = case.get("units", "mm")
    if units != "mm":
        unsupported.append(f"仅支持毫米单位（units={units!r}）")

    assembly = case.get("assembly")
    if not isinstance(assembly, dict):
        missing.append("缺少装配信息（assembly）")
        assembly = {}

    wall = assembly.get("wall")
    if not isinstance(wall, dict):
        missing.append("缺少壳壁参数（assembly.wall）")
        wall = {}
    wall_type = wall.get("type")
    if wall_type is None:
        missing.append("缺少壳壁类型（assembly.wall.type）")
    elif wall_type != "flat":
        unsupported.append(f"首版仅支持平直壳壁（assembly.wall.type={wall_type!r}）")

    if "thickness" not in wall:
        missing.append("缺少壳壁厚度（assembly.wall.thickness）")
    else:
        try:
            t = parse_dim(wall["thickness"], "assembly.wall.thickness")
            if t.lo <= 0:
                invalid.append("assembly.wall.thickness 必须大于 0")
        except ValueError as exc:
            invalid.append(str(exc))

    opening = assembly.get("opening")
    if not isinstance(opening, dict):
        missing.append("缺少开孔参数（assembly.opening）")
        opening = {}
    shape = opening.get("shape")
    if shape is None:
        missing.append("缺少开孔形状（assembly.opening.shape）")
    elif shape != "rect":
        unsupported.append(f"首版仅支持矩形通孔（assembly.opening.shape={shape!r}）")
    for key, label in (
        ("width", "开孔宽度"),
        ("height", "开孔高度"),
        ("offset_x", "水平偏心"),
        ("offset_y", "竖直偏心"),
    ):
        if key not in opening:
            missing.append(f"缺少{label}（assembly.opening.{key}）")
        else:
            try:
                parse_dim(opening[key], f"assembly.opening.{key}")
            except ValueError as exc:
                invalid.append(str(exc))

    if "target_clearance" not in assembly:
        missing.append("缺少目标单边间隙（assembly.target_clearance）")
    else:
        try:
            tc = parse_dim(assembly["target_clearance"], "assembly.target_clearance")
            if tc.lo < 0:
                invalid.append("assembly.target_clearance 不能为负")
        except ValueError as exc:
            invalid.append(str(exc))

    # Baseline: explicit d, or derived from board block
    baseline_ok = "d" in assembly and assembly["d"] is not None
    if baseline_ok:
        try:
            parse_dim(assembly["d"], "assembly.d")
        except ValueError as exc:
            invalid.append(str(exc))
            baseline_ok = False

    board = case.get("board")
    board_geom = None
    if board is not None:
        if not isinstance(board, dict):
            invalid.append("board 应为对象")
        else:
            conn = board.get("connector")
            if not isinstance(conn, dict):
                missing.append("缺少板内母座记录（board.connector）")
                conn = {}
            for key in ("x", "y", "rotation_deg"):
                if key not in conn:
                    missing.append(f"缺少母座板内坐标/转角（board.connector.{key}）")
            if "mouth_offset_local" not in conn:
                missing.append("缺少母座口相对封装原点的偏置（board.connector.mouth_offset_local）")
            if "facing_local" not in conn:
                missing.append("缺少接口方向（board.connector.facing_local）")
            elif isinstance(conn.get("facing_local"), (list, tuple)):
                fl = conn["facing_local"]
                if len(fl) != 2 or _normalise((float(fl[0]), float(fl[1]))) is None:
                    invalid.append("board.connector.facing_local 应为非零 [fx, fy]")
            surf = board.get("shell_outer_surface")
            if not isinstance(surf, dict):
                pass  # reported by the generic baseline check below
            else:
                for key in ("point", "outward_normal"):
                    if key not in surf:
                        missing.append(f"缺少安装基准字段（board.shell_outer_surface.{key}）")
            conn_complete = all(k in conn for k in ("x", "y", "rotation_deg", "mouth_offset_local", "facing_local"))
            surf_complete = isinstance(surf, dict) and all(k in surf for k in ("point", "outward_normal"))
            if conn_complete and surf_complete:
                try:
                    board_geom = board_geometry(case)
                except ValueError as exc:
                    msg = str(exc)
                    if "朝向" in msg:
                        unsupported.append(msg)
                    else:
                        invalid.append(msg)
            if board_geom is not None and not baseline_ok:
                baseline_ok = True
            try:
                parse_outline(case)
            except ValueError as exc:
                invalid.append(str(exc))
    if not baseline_ok:
        missing.append("缺少安装基准：装配内缩距离 d（assembly.d）或完整的 board 几何")

    # Connector
    connector = case.get("connector")
    if not isinstance(connector, dict):
        missing.append("缺少母座参数（connector）")
        connector = {}
    plug_style = connector.get("plug_style")
    if plug_style is None:
        missing.append("缺少接口方向/插头形式（connector.plug_style）")
    elif plug_style != "straight":
        unsupported.append(f"首版仅支持直头水平直插（connector.plug_style={plug_style!r}）")
    for key, label in (("mouth_width", "母座口宽"), ("mouth_height", "母座口高")):
        if key not in connector:
            missing.append(f"缺少{label}（connector.{key}）")
        else:
            try:
                v = parse_dim(connector[key], f"connector.{key}")
                if v.lo <= 0:
                    invalid.append(f"connector.{key} 必须大于 0")
            except ValueError as exc:
                invalid.append(str(exc))

    # Metal head (shared by all cables)
    metal = case.get("metal_head")
    if not isinstance(metal, dict):
        missing.append("缺少金属头尺寸（metal_head）")
        metal = {}
    for key, label in (("width", "金属头宽"), ("height", "金属头高")):
        if key not in metal:
            missing.append(f"缺少{label}（metal_head.{key}）")
        else:
            try:
                v = parse_dim(metal[key], f"metal_head.{key}")
                if v.lo <= 0:
                    invalid.append(f"metal_head.{key} 必须大于 0")
            except ValueError as exc:
                invalid.append(str(exc))

    # Cables
    cables = case.get("cables")
    if not isinstance(cables, list) or not cables:
        missing.append("缺少线材清单（cables）")
    else:
        seen = set()
        for i, cable in enumerate(cables):
            label = f"线材[{i}]"
            if not isinstance(cable, dict):
                invalid.append(f"cables[{i}] 应为对象")
                continue
            cid = cable.get("id")
            if not isinstance(cid, str) or not cid:
                missing.append(f"{label} 缺少编号（cables[{i}].id）")
            else:
                label = f"线材“{cid}”"
                if cid in seen:
                    invalid.append(f"线材编号重复：{cid}")
                seen.add(cid)
            if "s" not in cable:
                missing.append(f"{label} 缺少完全插合间距 s（cables[{i}].s）")
            else:
                try:
                    parse_dim(cable["s"], f"cables[{i}].s")
                except ValueError as exc:
                    invalid.append(str(exc))
            shield = cable.get("shield")
            segments = shield.get("segments") if isinstance(shield, dict) else None
            if not isinstance(segments, list) or not segments:
                missing.append(f"{label} 缺少护套截面（cables[{i}].shield.segments）")
                continue
            last_from = 0.0
            for j, seg in enumerate(segments):
                if not isinstance(seg, dict):
                    invalid.append(f"{label} 护套段[{j}] 应为对象")
                    continue
                for key, desc in (
                    ("from", "起点（距护套前缘）"),
                    ("width", "宽度"),
                    ("height", "高度"),
                ):
                    if key not in seg:
                        missing.append(f"{label} 护套段[{j}] 缺少{desc}（from/width/height）")
                    else:
                        try:
                            v = parse_dim(seg[key], f"cables[{i}].shield.segments[{j}].{key}")
                            if key == "from":
                                if j == 0 and abs(v.lo) > 1e-9:
                                    invalid.append(f"{label} 护套第 1 段起点应为 0")
                                if j > 0 and v.lo < last_from - 1e-9:
                                    invalid.append(f"{label} 护套各段起点须递增且不重叠")
                                last_from = v.hi
                            elif v.lo <= 0:
                                invalid.append(f"{label} 护套段[{j}].{key} 必须大于 0")
                        except ValueError as exc:
                            invalid.append(str(exc))
                if "to" in seg and seg["to"] is not None:
                    try:
                        to = parse_dim(seg["to"], f"cables[{i}].shield.segments[{j}].to")
                        if "from" in seg:
                            frm = parse_dim(seg["from"])
                            if to.hi <= frm.lo:
                                invalid.append(f"{label} 护套段[{j}] 的 to 必须大于 from")
                    except ValueError as exc:
                        invalid.append(str(exc))

    return {
        "missing": missing,
        "invalid": invalid,
        "unsupported": unsupported,
        "notes": notes,
        "board_geometry": board_geom,
    }
