"""Compare two revisions of a case with the same shell and cable list."""
from __future__ import annotations

from .engine import evaluate
from .intervals import parse_dim, r3
from .model import (
    ST_BLOCKED,
    ST_INSUFFICIENT,
    ST_PASS,
    ST_REVIEW,
    STATUS_LABELS,
)

_RANK = {ST_PASS: 0, ST_INSUFFICIENT: 1, ST_REVIEW: 2, ST_BLOCKED: 3}


def _change_word(before: str, after: str) -> str:
    rb, ra = _RANK.get(before, -1), _RANK.get(after, -1)
    if ra > rb:
        return "degraded"
    if ra < rb:
        return "improved"
    return "unchanged"


def compare_cases(before: dict, after: dict) -> dict:
    """Compare ``after`` against ``before``; refuse when the baseline is unclear."""
    reasons: list[str] = []
    res_b = evaluate(before)
    res_a = evaluate(after)

    for tag, res in (("改版前", res_b), ("改版后", res_a)):
        if res["overall_status"] in ("missing", "invalid", "unsupported"):
            for msg in res["missing"]:
                reasons.append(f"{tag}：{msg}")
            for msg in res["invalid"]:
                reasons.append(f"{tag}：{msg}")
            for msg in res["unsupported"]:
                reasons.append(f"{tag}：{msg}")
    if res_b["baseline"] is None or res_a["baseline"] is None:
        reasons.append("无法确认共同的装配基准（两版都需要 assembly.d 或完整的 board 几何），阻止自动对比")

    cables_b = before.get("cables") or []
    cables_a = after.get("cables") or []
    ids_b = [c.get("id") for c in cables_b if isinstance(c, dict)]
    ids_a = [c.get("id") for c in cables_a if isinstance(c, dict)]
    if ids_b != ids_a:
        reasons.append("两版线材清单的编号或顺序不同，无法逐根对比同一批线材")

    if reasons:
        return {"schema": "usbc-fit-compare/v1", "ok": False, "reasons": reasons}

    # Dimension changes at the assembly level
    changes: list[dict] = []
    b_base, a_base = res_b["baseline"], res_a["baseline"]

    db, da = b_base["d"]["nominal"], a_base["d"]["nominal"]
    if abs(da - db) > 1e-9:
        delta = da - db
        sign = "+" if delta > 0 else ""
        changes.append(
            {
                "item": "d",
                "label": "母座内缩距离 d",
                "before": db,
                "after": da,
                "delta": r3(delta),
                "text": f"母座内缩距离 d 从 {db:.3f} mm 变为 {da:.3f} mm（{sign}{delta:.3f} mm）",
            }
        )
    for key, label in (("width", "开孔宽度"), ("height", "开孔高度"), ("offset_x", "水平偏心"), ("offset_y", "竖直偏心")):
        vb, va = b_base["opening"][key]["nominal"], a_base["opening"][key]["nominal"]
        if abs(va - vb) > 1e-9:
            delta = va - vb
            sign = "+" if delta > 0 else ""
            changes.append(
                {
                    "item": f"opening.{key}",
                    "label": label,
                    "before": vb,
                    "after": va,
                    "delta": r3(delta),
                    "text": f"{label}从 {vb:.3f} mm 变为 {va:.3f} mm（{sign}{delta:.3f} mm）",
                }
            )
    tb, ta = b_base["wall_thickness"]["nominal"], a_base["wall_thickness"]["nominal"]
    if abs(ta - tb) > 1e-9:
        changes.append(
            {
                "item": "wall_thickness",
                "label": "壳壁厚度",
                "before": tb,
                "after": ta,
                "delta": r3(ta - tb),
                "text": f"壳壁厚度从 {tb:.3f} mm 变为 {ta:.3f} mm",
            }
        )

    # Per-cable comparison
    rows = []
    for cb, ca in zip(res_b["cables"], res_a["cables"]):
        cid = cb["id"]
        extra: list[str] = []
        sb, sa = parse_dim(cables_b[ids_b.index(cid)]["s"]), parse_dim(cables_a[ids_a.index(cid)]["s"])
        if abs(sa.nominal - sb.nominal) > 1e-9:
            extra.append(f"线材“{cid}”的 s 从 {sb.nominal:.3f} mm 变为 {sa.nominal:.3f} mm")
        rows.append(
            {
                "id": cid,
                "before_status": cb["status"],
                "before_label": cb["status_label"],
                "after_status": ca["status"],
                "after_label": ca["status_label"],
                "change": _change_word(cb["status"], ca["status"]),
                "before_front_position": cb["front_position"]["nominal"],
                "after_front_position": ca["front_position"]["nominal"],
                "before_location": cb["first_blocking_location"],
                "after_location": ca["first_blocking_location"],
                "extra_changes": extra,
                "suggestions": ca["suggestions"],
            }
        )
    for r in rows:
        for x in r["extra_changes"]:
            changes.append({"item": "cable.s", "label": "线材 s", "text": x})

    overall_change = _change_word(res_b["overall_status"], res_a["overall_status"])
    board = None
    for case in (before, after):
        b = case.get("board")
        if isinstance(b, dict):
            conn = b.get("connector") or {}
            board = {"ref": conn.get("ref"), "pcb": b.get("pcb")}
            break

    return {
        "schema": "usbc-fit-compare/v1",
        "ok": True,
        "name_before": res_b["case"],
        "name_after": res_a["case"],
        "board": board,
        "changes": changes,
        "overall": {
            "before_status": res_b["overall_status"],
            "before_label": res_b["overall_label"],
            "after_status": res_a["overall_status"],
            "after_label": res_a["overall_label"],
            "change": overall_change,
        },
        "cables": rows,
    }
