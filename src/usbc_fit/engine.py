"""Geometry checker for USB-C plug vs. enclosure opening fit.

Coordinate convention
---------------------
* ``d`` — signed distance from the shell **outer surface** inward to the
  connector mouth.  Positive means the mouth is recessed.
* ``s`` — distance from the connector mouth to the plastic over-mould front
  when the plug is fully mated with no shell present (per cable).
* ``p = d - s`` — position of the over-mould front relative to the outer
  surface.  Negative: still outside the shell.  Positive: part of the
  over-mould has to enter the opening.
* The wall occupies the axial range ``[0, t]``.
* ``offset_x`` / ``offset_y`` are the absolute eccentricities between the
  opening centre and the plug/connector axis (hole centre offset).

Only horizontal straight plugs, a flat wall and a rectangular through-hole
are supported.  No 3D shell, rounded hole, right-angle plug or curved wall.
"""
from __future__ import annotations

from .intervals import Interval, dim_json, parse_dim, r3
from . import model
from .model import (
    ST_BLOCKED,
    ST_INSUFFICIENT,
    ST_INVALID,
    ST_MISSING,
    ST_PASS,
    ST_REVIEW,
    ST_UNSUPPORTED,
    STATUS_LABELS,
    validate_case,
    worst_status,
)

EPS = 1e-9


def _dim(d, key, name=None):
    return parse_dim(d[key], name or key)


def _margin(hole: Interval, part: Interval, offset: Interval) -> Interval:
    """Single-side clearance interval: (hole - part) / 2 - |offset|."""
    off = offset.abs()
    lo = (hole.lo - part.hi) / 2.0 - off.hi
    hi = (hole.hi - part.lo) / 2.0 - off.lo
    return Interval(lo, hi)


def _classify_margin(m: Interval, target: float) -> str:
    if m.hi < -EPS:
        return ST_BLOCKED
    if m.lo < -EPS:
        return ST_REVIEW          # tolerance interval straddles zero
    if m.lo < target - EPS:
        return ST_INSUFFICIENT    # never negative, but below the target
    return ST_PASS


def _margin_detail(axis: str, hole: Interval, part: Interval, offset: Interval, target: float) -> dict:
    off = offset.abs()
    m = _margin(hole, part, off)
    status = _classify_margin(m, target)
    return {
        "axis": axis,
        "hole": dim_json(hole),
        "part": dim_json(part),
        "offset": dim_json(off),
        "margin": dim_json(m),
        "target": r3(target),
        "status": status,
        "status_label": STATUS_LABELS[status],
    }


def _required_size(part: Interval, offset: Interval, target: float) -> float:
    """Worst-case opening size (one axis) to keep the target clearance."""
    return part.hi + 2.0 * (offset.abs().hi + target)


def _suggest_enlarge(part_label: str, axis: str, hole: Interval, part: Interval, offset: Interval, target: float) -> dict | None:
    need = _required_size(part, offset, target)
    if need <= hole.nominal + EPS:
        return None
    delta = need - hole.nominal
    axis_cn = "宽度" if axis == "x" else "高度"
    return {
        "kind": "enlarge_opening",
        "part": part_label,
        "axis": axis,
        "axis_label": axis_cn,
        "current_hole_nominal": r3(hole.nominal),
        "required_hole_at_least": r3(need),
        "delta": r3(delta),
        "text": (
            f"{part_label}在{axis_cn}方向需要开孔 ≥ {r3(need)} mm"
            f"（当前 {r3(hole.nominal)} mm，需增加 {r3(delta)} mm）"
        ),
    }


def _segment_list(cable: dict) -> list[dict]:
    out = []
    for i, seg in enumerate(cable.get("shield", {}).get("segments", [])):
        frm = parse_dim(seg["from"])
        to = parse_dim(seg["to"]) if seg.get("to") is not None else None
        out.append(
            {
                "index": i,
                "from": frm,
                "to": to,
                "width": parse_dim(seg["width"]),
                "height": parse_dim(seg["height"]),
            }
        )
    return out


def _segment_overlap(p: Interval, frm: Interval, to: Interval | None, thickness: Interval) -> tuple[bool, bool]:
    """Return (possible, definite) that the segment crosses the wall range [0, t]."""
    f_lo, f_hi = frm.lo, frm.hi
    possible = (p.hi - f_lo > EPS) and (to is None or p.lo - to.hi < thickness.hi - EPS)
    definite = (p.lo - f_hi > EPS) and (to is None or p.hi - to.lo < thickness.lo - EPS)
    return possible, definite


def evaluate(case: dict) -> dict:
    """Evaluate one case and return a JSON-serialisable result."""
    name = case.get("name") or case.get("id") or "未命名案例"
    val = validate_case(case)
    missing, invalid, unsupported = val["missing"], val["invalid"], val["unsupported"]
    notes = list(val["notes"])

    result = {
        "schema": "usbc-fit-result/v1",
        "case": name,
        "description": case.get("description", ""),
        "overall_status": ST_PASS,
        "overall_label": STATUS_LABELS[ST_PASS],
        "missing": missing,
        "invalid": invalid,
        "unsupported": unsupported,
        "baseline": None,
        "components": [],
        "cables": [],
        "suggestions": [],
        "notes": notes,
    }

    statuses: list[str] = []
    if unsupported:
        statuses.append(ST_UNSUPPORTED)
    if invalid:
        statuses.append(ST_INVALID)
    if missing:
        statuses.append(ST_MISSING)
    if statuses:
        result["overall_status"] = worst_status(statuses)
        result["overall_label"] = STATUS_LABELS[result["overall_status"]]
        return result

    # ----- baseline -------------------------------------------------------
    assembly = case["assembly"]
    wall = assembly["wall"]
    opening = assembly["opening"]
    thickness = parse_dim(wall["thickness"])
    hole_w = parse_dim(opening["width"])
    hole_h = parse_dim(opening["height"])
    off_x = parse_dim(opening["offset_x"])
    off_y = parse_dim(opening["offset_y"])
    target = parse_dim(assembly["target_clearance"]).nominal

    if "d" in assembly and assembly["d"] is not None:
        d = parse_dim(assembly["d"])
        d_source = "assembly.d"
    else:
        d = val["board_geometry"]["d"]
        d_source = "board"

    result["baseline"] = {
        "d": dim_json(d),
        "d_source": d_source,
        "wall_thickness": dim_json(thickness),
        "opening": {
            "shape": opening["shape"],
            "width": dim_json(hole_w),
            "height": dim_json(hole_h),
            "offset_x": dim_json(off_x.abs()),
            "offset_y": dim_json(off_y.abs()),
        },
        "target_clearance": r3(target),
    }
    if val["board_geometry"] is not None:
        bg = val["board_geometry"]
        result["baseline"]["board"] = {
            "ref": bg.get("ref"),
            "pcb": bg.get("pcb"),
            "mouth_point": [r3(bg["point"][0]), r3(bg["point"][1])],
            "facing": [r3(bg["facing"][0]), r3(bg["facing"][1])],
            "outward_normal": [r3(bg["normal"][0]), r3(bg["normal"][1])],
        }
        if case.get("_resolved"):
            result["baseline"]["resolved"] = case["_resolved"]

    # ----- helper builders --------------------------------------------------
    def check_part(part_key: str, part_label: str, width: Interval, height: Interval, *, applies: bool, note: str = "") -> dict:
        item = {
            "part": part_key,
            "label": part_label,
            "width": dim_json(width),
            "height": dim_json(height),
            "applies": applies,
            "note": note,
            "x": None,
            "y": None,
            "status": ST_PASS,
            "status_label": STATUS_LABELS[ST_PASS],
            "suggestions": [],
        }
        if not applies:
            item["note"] = note or "该部件不穿过孔口，未校核与开孔的关系"
            return item
        mx = _margin_detail("x", hole_w, width, off_x, target)
        my = _margin_detail("y", hole_h, height, off_y, target)
        item["x"], item["y"] = mx, my
        status = worst_status([mx["status"], my["status"]])
        item["status"] = status
        item["status_label"] = STATUS_LABELS[status]
        if status != ST_PASS:
            for axis, hole, off, detail in (("x", hole_w, off_x, mx), ("y", hole_h, off_y, my)):
                if detail["status"] != ST_PASS:
                    sug = _suggest_enlarge(part_label, axis, hole, width if axis == "x" else height, off, target)
                    if sug:
                        item["suggestions"].append(sug)
        return item

    # ----- connector vs opening -------------------------------------------
    # The connector body extends inwards from its mouth at d; it occupies the
    # wall range [0, t] only when d < t.
    conn_possible = d.lo < thickness.hi - EPS
    conn_definite = d.hi < thickness.lo - EPS
    conn = case["connector"]
    conn_w = parse_dim(conn["mouth_width"])
    conn_h = parse_dim(conn["mouth_height"])
    conn_note = ""
    if not conn_possible:
        conn_note = "母座口位于壳壁内侧（d ≥ 壁厚），不占用孔口"
    conn_item = check_part("connector", "母座口", conn_w, conn_h, applies=conn_possible, note=conn_note)
    if conn_possible and not conn_definite and conn_item["status"] == ST_PASS:
        conn_item["status"] = ST_REVIEW
        conn_item["status_label"] = STATUS_LABELS[ST_REVIEW]
        conn_item["note"] = "d 与壁厚关系存在公差重叠，母座是否穿过孔口待复核"
    result["components"].append(conn_item)

    # ----- metal head vs opening (always passes through the wall) ---------
    metal = case["metal_head"]
    metal_item = check_part(
        "metal_head",
        "金属头",
        parse_dim(metal["width"]),
        parse_dim(metal["height"]),
        applies=True,
    )
    result["components"].append(metal_item)

    # ----- cables ----------------------------------------------------------
    cable_results = []
    for cable in case["cables"]:
        cid = cable["id"]
        s = parse_dim(cable["s"])
        p = d - s  # over-mould front relative to the outer surface
        segs = _segment_list(cable)

        # axial state
        if p.hi < -EPS:
            axial_state = "outside"
            axial_label = f"护套停在壳外 {r3(-p.hi)} mm，不进入孔口"
            axial_status = ST_PASS
        elif p.lo > EPS:
            axial_state = "enters"
            axial_label = f"护套前缘需进入壳壁 {r3(p.nominal)} mm"
            axial_status = ST_PASS
        elif abs(p.lo) <= EPS and abs(p.hi) <= EPS:
            axial_state = "zero"
            axial_label = "护套前缘与壳外表面齐平（零轴向余量），待复核"
            axial_status = ST_REVIEW
        else:
            axial_state = "uncertain"
            axial_label = (
                f"护套前缘相对壳外表面为 {r3(p.nominal)} mm，"
                f"公差范围 [{r3(p.lo)}, {r3(p.hi)}] 跨越 0，待复核"
            )
            axial_status = ST_REVIEW

        cable_statuses = [axial_status]
        findings: list[str] = []
        suggestions: list[dict] = []
        seg_results: list[dict] = []
        first_block: str | None = None

        if axial_state == "outside":
            findings.append(axial_label)
        elif axial_state in ("zero", "uncertain"):
            findings.append(axial_label)
            suggestions.append(
                {
                    "kind": "axial_clearance",
                    "text": (
                        "需要确认护套前缘是否进入孔口：可增大内缩 d（或减小 s），"
                        "使 d − s 的整个公差范围都大于 0"
                    ),
                }
            )

        for seg in segs:
            possible, definite = _segment_overlap(p, seg["from"], seg["to"], thickness)
            seg_item = {
                "index": seg["index"],
                "from": dim_json(seg["from"]),
                "to": dim_json(seg["to"]) if seg["to"] is not None else None,
                "width": dim_json(seg["width"]),
                "height": dim_json(seg["height"]),
                "overlaps_wall": "definite" if definite else ("possible" if possible else "no"),
                "x": None,
                "y": None,
                "status": ST_PASS,
                "status_label": STATUS_LABELS[ST_PASS],
                "note": "",
            }
            if not possible:
                if seg["from"].lo > 0 and p.hi - seg["from"].lo <= EPS:
                    outside_by = -(p.nominal - seg["from"].nominal)
                    seg_item["note"] = f"该段仍在壳外约 {r3(outside_by)} mm"
                    findings.append(f"护套第 {seg['index'] + 1} 段：{seg_item['note']}")
                elif seg["to"] is not None and p.lo - seg["to"].hi >= thickness.hi - EPS:
                    seg_item["note"] = "该段已越过壳壁内表面，位于壳体内腔"
                    findings.append(f"护套第 {seg['index'] + 1} 段：{seg_item['note']}")
                else:
                    seg_item["note"] = "该段不经过壳壁"
                seg_results.append(seg_item)
                continue

            mx = _margin_detail("x", hole_w, seg["width"], off_x, target)
            my = _margin_detail("y", hole_h, seg["height"], off_y, target)
            seg_item["x"], seg_item["y"] = mx, my
            if definite:
                st = worst_status([mx["status"], my["status"]])
                seg_item["note"] = (
                    f"该段需穿过壳壁：水平余量 {r3(mx['margin']['nominal'])} mm，"
                    f"竖直余量 {r3(my['margin']['nominal'])} mm"
                )
            else:
                st = ST_REVIEW
                seg_item["note"] = "该段可能进入孔口（位置受公差影响），待复核"
            seg_item["status"] = st
            seg_item["status_label"] = STATUS_LABELS[st]
            seg_results.append(seg_item)
            cable_statuses.append(st)
            findings.append(f"护套第 {seg['index'] + 1} 段：{seg_item['note']}（{STATUS_LABELS[st]}）")

            if st == ST_BLOCKED and first_block is None:
                first_block = (
                    f"护套第 {seg['index'] + 1} 段前缘与壳外表面（孔口）"
                )
            if st != ST_PASS:
                for axis, hole, off, detail, dim in (
                    ("x", hole_w, off_x, mx, seg["width"]),
                    ("y", hole_h, off_y, my, seg["height"]),
                ):
                    if detail["status"] != ST_PASS:
                        sug = _suggest_enlarge(f"护套第 {seg['index'] + 1} 段", axis, hole, dim, off, target)
                        if sug:
                            suggestions.append(sug)
                # alternative: keep this segment outside the shell
                if seg["from"].nominal > 0 or st == ST_BLOCKED:
                    frm = seg["from"].nominal
                    p_nom = p.nominal
                    if p_nom - frm > EPS:
                        need_reduce = p_nom - frm
                        d_cap = d.nominal - need_reduce
                        suggestions.append(
                            {
                                "kind": "reduce_recess",
                                "segment": seg["index"],
                                "text": (
                                    f"或把护套第 {seg['index'] + 1} 段留在壳外："
                                    f"内缩 d 需 ≤ {r3(d_cap)} mm（当前 {r3(d.nominal)}，"
                                    f"需减小 {r3(need_reduce)} mm）"
                                ),
                            }
                        )

        cable_status = worst_status(cable_statuses)
        if first_block is None and cable_status == ST_BLOCKED:
            first_block = "孔口截面"
        cable_results.append(
            {
                "id": cid,
                "s": dim_json(s),
                "front_position": dim_json(p),
                "axial": {
                    "state": axial_state,
                    "label": axial_label,
                    "status": axial_status,
                    "status_label": STATUS_LABELS[axial_status],
                    "nominal": r3(p.nominal),
                    "lo": r3(p.lo),
                    "hi": r3(p.hi),
                },
                "segments": seg_results,
                "status": cable_status,
                "status_label": STATUS_LABELS[cable_status],
                "first_blocking_location": first_block,
                "findings": findings,
                "suggestions": suggestions,
            }
        )
        result["cables"].append(cable_results[-1])
        for sg in suggestions:
            result["suggestions"].append({"cable": cid, **sg})

    # ----- aggregate -------------------------------------------------------
    statuses = [c["status"] for c in result["components"]]
    statuses += [c["status"] for c in result["cables"]]
    overall = worst_status(statuses)
    result["overall_status"] = overall
    result["overall_label"] = STATUS_LABELS[overall]

    # First blocking location in assembly order: connector -> metal head -> cables
    first_block = None
    for comp in result["components"]:
        if comp["status"] == ST_BLOCKED and comp["applies"]:
            axis_txt = []
            if comp.get("x") and comp["x"]["status"] == ST_BLOCKED:
                axis_txt.append("水平")
            if comp.get("y") and comp["y"]["status"] == ST_BLOCKED:
                axis_txt.append("竖直")
            first_block = f"{comp['label']}与壳壁开孔（{'、'.join(axis_txt) or '余量'}不足）"
            break
    if first_block is None:
        for cable in result["cables"]:
            if cable["status"] == ST_BLOCKED:
                first_block = cable.get("first_blocking_location") or "护套与孔口"
                break
    result["first_blocking_location"] = first_block

    # Compare with two common simplifications on the same inputs
    try:
        max_w = 0.0
        max_h = 0.0
        for cable in case["cables"]:
            for seg in cable["shield"]["segments"]:
                max_w = max(max_w, parse_dim(seg["width"]).hi)
                max_h = max(max_h, parse_dim(seg["height"]).hi)
        need_w = max_w + 2.0 * (off_x.abs().hi + target)
        need_h = max_h + 2.0 * (off_y.abs().hi + target)
        conn_only_label = conn_item["status_label"]
        max_shield_label = (
            f"按最宽护套一律扩孔需要 {r3(need_w):.2f} × {r3(need_h):.2f} mm"
        )
        result["simplified"] = {
            "connector_only": {
                "status": conn_item["status"],
                "label": "仅按母座外形判断：" + conn_only_label,
                "misses_shield_block": bool(
                    conn_item["status"] == ST_PASS and overall in (ST_BLOCKED, ST_REVIEW, ST_INSUFFICIENT)
                ),
            },
            "max_shield": {
                "status": ST_PASS if (need_w <= hole_w.nominal + EPS and need_h <= hole_h.nominal + EPS) else ST_INSUFFICIENT,
                "label": max_shield_label,
                "required_width": r3(need_w),
                "required_height": r3(need_h),
                "overly_strict": bool(
                    overall == ST_PASS and (need_w > hole_w.nominal + EPS or need_h > hole_h.nominal + EPS)
                ),
            },
        }
    except Exception:
        result["simplified"] = None

    # Summary notes
    if result["overall_status"] == ST_PASS:
        notes.append("所有校核项均达到设定单边间隙目标。结果只针对输入几何，不代表电气、USB 合规或实物装配可靠性。")
    return result
