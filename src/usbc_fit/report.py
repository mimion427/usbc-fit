"""Offline HTML report renderer (no external assets or scripts)."""
from __future__ import annotations

from datetime import datetime
from html import escape

from . import __version__
from .model import STATUS_LABELS

_STATUS_CLASS = {
    "pass": "ok",
    "insufficient": "warn",
    "review": "warn",
    "blocked": "bad",
    "missing": "neutral",
    "invalid": "neutral",
    "unsupported": "neutral",
}

_CSS = """
:root { --ink:#173042; --muted:#5b7284; --line:#d7e0e6; --bg:#f5f8fa;
        --card:#ffffff; --ok:#15803d; --warn:#b45309; --bad:#b42318; --teal:#0b7a6b; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
       font-family:"Microsoft YaHei","PingFang SC","Segoe UI",system-ui,sans-serif;
       line-height:1.65; font-size:14px; }
main { max-width: 1040px; margin: 0 auto; padding: 28px 20px 60px; }
h1 { font-size: 26px; margin: 0 0 6px; }
h2 { font-size: 19px; margin: 34px 0 12px; padding-left: 10px; border-left: 4px solid var(--teal); }
h3 { font-size: 15px; margin: 0 0 8px; }
.sub { color: var(--muted); font-size: 13px; }
.badge { display:inline-block; padding: 3px 12px; border-radius: 999px; font-weight:700; font-size: 13px; }
.badge.ok { background:#e7f6ec; color:var(--ok); }
.badge.warn { background:#fdf2dc; color:var(--warn); }
.badge.bad { background:#fde8e6; color:var(--bad); }
.badge.neutral { background:#e8eef2; color:var(--muted); }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px 18px; margin:12px 0; }
.grid { display:grid; grid-template-columns: repeat(auto-fit,minmax(170px,1fr)); gap:12px; }
.kv .k { color:var(--muted); font-size:12px; }
.kv .v { font-size:16px; font-weight:600; }
table { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:10px; overflow:hidden; }
th, td { padding: 8px 10px; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; }
th { background:#eef3f6; font-size:12px; color:var(--muted); font-weight:600; }
tr:last-child td { border-bottom:none; }
.small { font-size:12px; color:var(--muted); }
.mono { font-family: Consolas, "SFMono-Regular", monospace; }
ul.clean { margin:6px 0 0; padding-left:18px; }
.hint { background:#eef7f6; border:1px solid #bfe0db; border-radius:8px; padding:10px 14px; }
.warnbox { background:#fdf6e8; border:1px solid #f0d8a8; border-radius:8px; padding:10px 14px; }
.badbox { background:#fdf0ef; border:1px solid #f2c4bf; border-radius:8px; padding:10px 14px; }
.cable { margin-top:18px; }
.cable header { display:flex; align-items:center; gap:10px; margin-bottom:6px; }
.cable header h3 { margin:0; }
svg { width:100%; height:auto; display:block; background:#fbfdfe; border:1px solid var(--line); border-radius:8px; }
footer { margin-top:36px; color:var(--muted); font-size:12px; border-top:1px solid var(--line); padding-top:14px; }
@media print { body { background:#fff; } main { padding:0; } .card { break-inside: avoid; } }
"""


def _cls(status: str) -> str:
    return _STATUS_CLASS.get(status, "neutral")


def _badge(status: str, label: str | None = None) -> str:
    text = label or STATUS_LABELS.get(status, status)
    return f'<span class="badge {_cls(status)}">{escape(text)}</span>'


def _fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        return f"{v:.2f}"
    return escape(str(v))


def _dim_text(dim: dict | None, with_tol: bool = True) -> str:
    if not dim:
        return "—"
    s = f"{dim['nominal']:.2f}"
    if with_tol and dim.get("tol", 0) > 1e-9:
        s += f" ± {dim['tol']:.2f}"
    return s


def _margin_cell(detail: dict | None) -> str:
    if not detail:
        return "—"
    m = detail["margin"]
    text = f"{m['nominal']:.2f}"
    if m["tol"] > 1e-9:
        text += f"（[{m['lo']:.2f}, {m['hi']:.2f}]）"
    return f"{escape(text)} {_badge(detail['status'], detail['status_label'])}"


def _seg_color(status: str, overlaps: str) -> tuple[str, str]:
    if overlaps == "no":
        return "#eef3f6", "#7b93a3"
    return {
        "blocked": ("#fde8e6", "#b42318"),
        "review": ("#fdf2dc", "#b45309"),
        "insufficient": ("#fdf2dc", "#b45309"),
        "pass": ("#e7f6ec", "#15803d"),
    }.get(status, ("#eef3f6", "#5b7284"))


def _svg_cross_section(result: dict, cable: dict, uid: int = 0) -> str:
    """Two-panel technical illustration: axial section + opening front view."""
    base = result["baseline"]
    if not base:
        return ""
    d = base["d"]["nominal"]
    t = base["wall_thickness"]["nominal"]
    p = cable["front_position"]["nominal"]
    hole_w = base["opening"]["width"]["nominal"]
    hole_h = base["opening"]["height"]["nominal"]
    offset_x = base["opening"]["offset_x"]["nominal"]
    offset_y = base["opening"]["offset_y"]["nominal"]
    comps = {c["part"]: c for c in result.get("components", [])}
    conn_w = comps["connector"]["width"]["nominal"] if "connector" in comps else 8.94
    conn_h = comps["connector"]["height"]["nominal"] if "connector" in comps else 3.16
    metal_w = comps["metal_head"]["width"]["nominal"] if "metal_head" in comps else 8.30
    metal_h = comps["metal_head"]["height"]["nominal"] if "metal_head" in comps else 2.40

    segs = cable["segments"]
    W, H = 920, 362
    LEFT_X0, LEFT_X1 = 44, 612
    cy = 184
    plots = []
    plots.append(f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="插接截面与孔口正视图">')
    plots.append(
        f'<defs>'
        f'<pattern id="hatch{uid}" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<line x1="0" y1="0" x2="0" y2="7" stroke="#a9bac6" stroke-width="1.1"/></pattern>'
        f'<marker id="arrE{uid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M0,0 L10,5 L0,10 z" fill="#5b7284"/></marker>'
        f'<marker id="arrS{uid}" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M10,0 L0,5 L10,10 z" fill="#5b7284"/></marker>'
        f'</defs>'
    )

    # ---------------- geometry of the axial panel ----------------
    max_extent = 0.4
    for s in segs:
        if s["to"] is not None:
            max_extent = max(max_extent, s["to"]["nominal"])
    xmin = min(p - max(1.9, max_extent + 0.5), -1.2)
    xmax = max(d + 2.0, t + 0.8, 1.6)
    sx = (LEFT_X1 - LEFT_X0) / (xmax - xmin)

    def X(v: float) -> float:
        return LEFT_X0 + (v - xmin) * sx

    max_h = max(hole_h, conn_h, metal_h, max(s["height"]["nominal"] for s in segs))
    vy = 108.0 / max(max_h, 0.1)

    plots.append('<text x="24" y="24" font-size="12.5" font-weight="700" fill="#173042">① 轴向截面（沿插接方向）</text>')
    plots.append(f'<text x="636" y="24" font-size="11.5" fill="#7a4b9b" text-anchor="end">护套前缘 p = d − s = {p:.2f} mm</text>')
    plots.append(f'<line x1="{LEFT_X0 - 8}" y1="{cy}" x2="{LEFT_X1 + 8}" y2="{cy}" stroke="#c9d6de" stroke-width="1" stroke-dasharray="9 5"/>')

    # wall blocks with hatch
    hole_px = hole_h * vy
    wall_out = 24.0
    wx1, wx2 = X(0.0), X(t)
    wt = max(wx2 - wx1, 3.0)
    plots.append(
        f'<rect x="{wx1:.1f}" y="{cy - hole_px / 2 - wall_out:.1f}" width="{wt:.1f}" height="{wall_out:.1f}" '
        f'fill="url(#hatch{uid})" stroke="#7b93a3" stroke-width="1.2"/>'
    )
    plots.append(
        f'<rect x="{wx1:.1f}" y="{cy + hole_px / 2:.1f}" width="{wt:.1f}" height="{wall_out:.1f}" '
        f'fill="url(#hatch{uid})" stroke="#7b93a3" stroke-width="1.2"/>'
    )
    plots.append(f'<line x1="{wx1:.1f}" y1="82" x2="{wx1:.1f}" y2="300" stroke="#7b93a3" stroke-width="1.4"/>')
    plots.append(f'<line x1="{wx2:.1f}" y1="82" x2="{wx2:.1f}" y2="300" stroke="#7b93a3" stroke-width="1.2" stroke-dasharray="4 4"/>')
    plots.append(f'<text x="{wx1:.1f}" y="316" font-size="11" fill="#5b7284" text-anchor="middle">壳外表面</text>')
    plots.append(f'<text x="{wx2 + 6:.1f}" y="316" font-size="11" fill="#5b7284" text-anchor="start">壳内表面</text>')
    plots.append(
        f'<text x="{wx1 + wt / 2:.1f}" y="{cy - hole_px / 2 - wall_out - 6:.1f}" font-size="10.5" fill="#3f5666" '
        f'text-anchor="middle" stroke="#fbfdfe" stroke-width="3" paint-order="stroke">壁厚 t={t:.2f}</text>'
    )

    # metal head (drawn behind shield)
    metal_left = max(xmin + 0.15, min(p, d - 1.6))
    metal_h_px = metal_h * vy
    if d > metal_left:
        plots.append(
            f'<rect x="{X(metal_left):.1f}" y="{cy - metal_h_px / 2:.1f}" width="{max((d - metal_left) * sx, 3):.1f}" '
            f'height="{metal_h_px:.1f}" rx="3" fill="#d7e8f5" stroke="#3b7ea1" stroke-width="1.2"/>'
        )
    # shield segments
    for s in segs:
        frm = s["from"]["nominal"]
        to = s["to"]["nominal"] if s["to"] is not None else None
        x2 = X(p - frm)
        x1 = X(p - to) if to is not None else LEFT_X0 - 12
        x1 = max(x1, LEFT_X0 - 10)
        x2 = max(x2, x1 + 2)
        h_px = s["height"]["nominal"] * vy
        fill, stroke = _seg_color(s["status"], s["overlaps_wall"])
        dash = ' stroke-dasharray="5 4"' if s["overlaps_wall"] == "no" else ""
        plots.append(
            f'<rect x="{x1:.1f}" y="{cy - h_px / 2:.1f}" width="{max(x2 - x1, 2):.1f}" height="{h_px:.1f}" '
            f'rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.4"{dash}/>'
        )
        label = f'护套 {s["index"] + 1}'
        if (x2 - x1) > 64:
            plots.append(
                f'<text x="{(x1 + x2) / 2:.1f}" y="{cy + 4:.1f}" font-size="11" fill="{stroke}" '
                f'text-anchor="middle" font-weight="600">{label}</text>'
            )
        else:
            plots.append(
                f'<text x="{(x1 + x2) / 2:.1f}" y="{cy - h_px / 2 - 7:.1f}" font-size="10.5" fill="{stroke}" '
                f'text-anchor="middle">{label}</text>'
            )

    # connector body and mouth line
    conn_h_px = conn_h * vy
    conn_disp = min(1.25, max(0.65, xmax - d - 0.35))
    cx2 = X(d) + conn_disp * sx
    plots.append(
        f'<rect x="{X(d):.1f}" y="{cy - conn_h_px / 2:.1f}" width="{max(cx2 - X(d), 6):.1f}" '
        f'height="{conn_h_px:.1f}" rx="3" fill="#d7efe9" stroke="#0b7a6b" stroke-width="1.2"/>'
    )
    if cx2 - X(d) > 38:
        plots.append(f'<text x="{(X(d) + cx2) / 2:.1f}" y="{cy + 4:.1f}" font-size="11" fill="#0b7a6b" text-anchor="middle" font-weight="600">母座</text>')
    plots.append(f'<line x1="{X(d):.1f}" y1="82" x2="{X(d):.1f}" y2="300" stroke="#0b7a6b" stroke-width="2"/>')
    plots.append(
        f'<text x="{X(d) + 5:.1f}" y="{cy - conn_h_px / 2 - 7:.1f}" font-size="11" fill="#0b7a6b" '
        f'text-anchor="start" stroke="#fbfdfe" stroke-width="3" paint-order="stroke">母座口</text>'
    )
    # shield front marker
    plots.append(f'<line x1="{X(p):.1f}" y1="82" x2="{X(p):.1f}" y2="300" stroke="#7a4b9b" stroke-width="1.5" stroke-dasharray="3 3"/>')

    # dimension arrows: d on row 44, s on row 70
    def dim_arrow(xa: float, xb: float, y: float, label: str) -> None:
        if abs(xb - xa) < 2:
            xb = xa + 2
        plots.append(
            f'<line x1="{xa:.1f}" y1="{y}" x2="{xb:.1f}" y2="{y}" stroke="#5b7284" stroke-width="1.1" '
            f'marker-start="url(#arrS{uid})" marker-end="url(#arrE{uid})"/>'
        )
        plots.append(f'<line x1="{xa:.1f}" y1="{y - 4}" x2="{xa:.1f}" y2="{y + 4}" stroke="#5b7284" stroke-width="1"/>')
        plots.append(f'<line x1="{xb:.1f}" y1="{y - 4}" x2="{xb:.1f}" y2="{y + 4}" stroke="#5b7284" stroke-width="1"/>')
        plots.append(
            f'<text x="{(xa + xb) / 2:.1f}" y="{y - 6}" font-size="11.5" fill="#31495b" text-anchor="middle" font-weight="600">{label}</text>'
        )

    dim_arrow(X(0.0), X(d), 44, f"d = {d:.2f}")
    s_xa, s_xb = X(p), X(d)
    if s_xb - s_xa >= 46:
        dim_arrow(s_xa, s_xb, 70, f"s = {cable['s']['nominal']:.2f}")
    else:
        plots.append(f'<line x1="{s_xa:.1f}" y1="62" x2="{s_xb:.1f}" y2="62" stroke="#7a4b9b" stroke-width="1.4"/>')
        plots.append(f'<text x="{s_xb + 6:.1f}" y="66" font-size="11" fill="#7a4b9b" text-anchor="start">s = {cable["s"]["nominal"]:.2f}</text>')

    # legend bottom-left
    legend = [
        ("url(#hatch" + str(uid) + ")", "#7b93a3", "壳壁"),
        ("#d7e8f5", "#3b7ea1", "金属头"),
        ("#d7efe9", "#0b7a6b", "母座"),
        ("#e7f6ec", "#15803d", "满足"),
        ("#fdf2dc", "#b45309", "临界/不足"),
        ("#fde8e6", "#b42318", "受阻"),
    ]
    lx = 24
    for fill, stroke, txt in legend:
        plots.append(f'<rect x="{lx}" y="334" width="12" height="12" rx="2" fill="{fill}" stroke="{stroke}" stroke-width="1.1"/>')
        plots.append(f'<text x="{lx + 17}" y="344" font-size="10.5" fill="#5b7284">{txt}</text>')
        lx += 26 + len(txt) * 10.5

    # ---------------- right inset: opening front view ----------------
    PX, PY, PW, PH = 648, 34, 250, 280
    plots.append(f'<rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="10" fill="#f7fafc" stroke="#d7e0e6" stroke-width="1"/>')
    plots.append(f'<text x="{PX + 12}" y="{PY + 20}" font-size="12" font-weight="700" fill="#173042">② 孔口正视</text>')
    sev = {"blocked": 3, "review": 2, "insufficient": 1, "pass": 0}
    entering = [s for s in segs if s["overlaps_wall"] != "no"]
    pool = entering or segs
    gov = max(pool, key=lambda s: (sev.get(s["status"], 0), s["width"]["nominal"]))
    part_w = gov["width"]["nominal"]
    part_h = gov["height"]["nominal"]
    g_status = gov["status"]
    g_overlap = gov["overlaps_wall"]
    g_fill, g_stroke = _seg_color(g_status, g_overlap)
    if g_overlap == "no":
        g_fill, g_stroke = "#eef3f6", "#7b93a3"

    span_w = max(hole_w + 2 * offset_x, part_w + 2 * offset_x) + 0.8
    span_h = max(hole_h + 2 * offset_y, part_h + 2 * offset_y) + 0.8
    s2 = min((PW - 42) / span_w, 156.0 / span_h)
    pcx, pcy = PX + PW / 2, PY + 136

    hx = pcx + offset_x * s2
    hy = pcy - offset_y * s2
    plots.append(
        f'<rect x="{hx - hole_w * s2 / 2:.1f}" y="{hy - hole_h * s2 / 2:.1f}" width="{hole_w * s2:.1f}" '
        f'height="{hole_h * s2:.1f}" rx="3" fill="#ffffff" stroke="#5b7284" stroke-width="1.8"/>'
    )
    dash = ' stroke-dasharray="5 4"' if g_overlap == "no" else ""
    plots.append(
        f'<rect x="{pcx - part_w * s2 / 2:.1f}" y="{pcy - part_h * s2 / 2:.1f}" width="{part_w * s2:.1f}" '
        f'height="{part_h * s2:.1f}" rx="3" fill="{g_fill}" fill-opacity="0.72" stroke="{g_stroke}" stroke-width="1.8"{dash}/>'
    )
    plots.append(f'<line x1="{pcx - 10}" y1="{pcy}" x2="{pcx + 10}" y2="{pcy}" stroke="#9fb2bf" stroke-width="1"/>')
    plots.append(f'<line x1="{pcx}" y1="{pcy - 10}" x2="{pcx}" y2="{pcy + 10}" stroke="#9fb2bf" stroke-width="1"/>')

    cap1 = f"孔 {hole_w:.2f}×{hole_h:.2f} · 偏心 ({offset_x:.2f}, {offset_y:.2f})"
    plots.append(f'<text x="{PX + PW / 2:.1f}" y="{PY + PH - 54}" font-size="10.5" fill="#5b7284" text-anchor="middle">{cap1}</text>')
    seg_label = f"护套 {gov['index'] + 1}  {part_w:.2f}×{part_h:.2f}"
    plots.append(f'<text x="{PX + PW / 2:.1f}" y="{PY + PH - 38}" font-size="11" font-weight="600" fill="{g_stroke}" text-anchor="middle">{seg_label}</text>')
    if g_overlap == "no":
        plots.append(f'<text x="{PX + PW / 2:.1f}" y="{PY + PH - 20}" font-size="10.5" fill="#5b7284" text-anchor="middle">该段未进入孔口</text>')
    else:
        mx = gov["x"]["margin"]["nominal"] if gov.get("x") else None
        my = gov["y"]["margin"]["nominal"] if gov.get("y") else None
        if mx is not None and my is not None:
            cap2 = f"水平 {mx:+.2f} · 竖直 {my:+.2f} mm　{STATUS_LABELS[g_status]}"
            plots.append(f'<text x="{PX + PW / 2:.1f}" y="{PY + PH - 20}" font-size="10.5" fill="{g_stroke}" text-anchor="middle">{cap2}</text>')

    plots.append('<line x1="640" y1="42" x2="640" y2="320" stroke="#e1e9ee" stroke-width="1"/>')
    plots.append("</svg>")
    return "".join(plots)


def render_html(result: dict, case: dict | None = None, *, generated_at: str | None = None) -> str:
    """Render a single-case result as a standalone offline HTML page."""
    case = case or {}
    name = result.get("case") or "未命名案例"
    overall = result["overall_status"]
    when = generated_at or datetime.now().strftime("%Y-%m-%d %H:%M")

    out: list[str] = []
    out.append("<!DOCTYPE html>")
    out.append('<html lang="zh-CN"><head><meta charset="utf-8">')
    out.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    out.append(f"<title>{escape(name)} · USB-C 开孔适配检查报告</title>")
    out.append(f"<style>{_CSS}</style></head><body><main>")

    out.append('<header>')
    out.append(f"<h1>{escape(name)}</h1>")
    out.append(f'<div class="sub">USB-C 插头与外壳开孔适配检查报告 · {escape(when)} · usbc-fit {escape(__version__)}</div>')
    out.append(f'<p style="margin:10px 0 0">{_badge(overall, result["overall_label"])}')
    if result.get("first_blocking_location"):
        out.append(f' <span class="small">首个阻挡位置：{escape(result["first_blocking_location"])}</span>')
    out.append("</p></header>")
    if result.get("description"):
        out.append(f'<p class="sub">{escape(result["description"])}</p>')

    # Problems / missing data
    if result.get("missing") or result.get("invalid") or result.get("unsupported"):
        out.append('<div class="card warnbox"><h3>需要补充或超出范围</h3><ul class="clean">')
        for m in result.get("missing", []):
            out.append(f"<li>缺项：{escape(m)}</li>")
        for m in result.get("invalid", []):
            out.append(f"<li>输入有误：{escape(m)}</li>")
        for m in result.get("unsupported", []):
            out.append(f"<li>不支持：{escape(m)}</li>")
        out.append("</ul></div>")

    base = result.get("baseline")
    if base:
        out.append('<h2>装配与开孔参数</h2><div class="card grid">')
        cells = [
            ("母座内缩 d", _dim_text(base["d"]) + " mm"),
            ("壳壁厚度", _dim_text(base["wall_thickness"]) + " mm"),
            ("开孔宽度", _dim_text(base["opening"]["width"]) + " mm"),
            ("开孔高度", _dim_text(base["opening"]["height"]) + " mm"),
            ("水平偏心", _dim_text(base["opening"]["offset_x"]) + " mm"),
            ("竖直偏心", _dim_text(base["opening"]["offset_y"]) + " mm"),
            ("目标单边间隙", f'{base["target_clearance"]:.2f} mm'),
            ("d 来源", "装配给定" if base["d_source"] == "assembly.d" else "由 board 几何换算"),
        ]
        for k, v in cells:
            out.append(f'<div class="kv"><div class="k">{escape(k)}</div><div class="v">{escape(v)}</div></div>')
        out.append("</div>")
        board = base.get("board")
        if board:
            resolved = base.get("resolved") or {}
            src_bits = []
            if resolved.get("pcb"):
                src_bits.append(f"PCB {resolved['pcb']}")
            if resolved.get("ref"):
                src_bits.append(f"位号 {resolved['ref']}")
            if resolved.get("device"):
                src_bits.append(f"器件 {resolved['device']}")
            if resolved.get("footprint"):
                src_bits.append(f"封装 {resolved['footprint']}")
            if resolved.get("supplier_part"):
                src_bits.append(f"料号 {resolved['supplier_part']}")
            if resolved.get("method"):
                src_bits.append("读取方式 " + ("lceda-pro CLI" if resolved["method"] == "lceda-cli" else "直接解析 .epcb2"))
            mp = board.get("mouth_point")
            fc = board.get("facing")
            if mp:
                src_bits.append(f"母座口板内坐标 ({mp[0]:.3f}, {mp[1]:.3f}) mm")
            if fc:
                src_bits.append(f"朝向 ({fc[0]:.2f}, {fc[1]:.2f})")
            if resolved.get("edge_distances"):
                ed = resolved["edge_distances"]
                src_bits.append(f"封装原点到左/右/下/上板边 {ed.get('left_mm'):.3f}/{ed.get('right_mm'):.3f}/{ed.get('bottom_mm'):.3f}/{ed.get('top_mm'):.3f} mm")
            out.append('<p class="small" style="margin:0 0 6px">工程来源：' + escape(" · ".join(src_bits)) + '</p>')

    # Components
    if result.get("components"):
        out.append('<h2>母座与金属头校核</h2>')
        out.append("<table><thead><tr><th>部件</th><th>宽 × 高 / mm</th><th>水平单边余量 / mm</th><th>竖直单边余量 / mm</th><th>判定</th><th>说明</th></tr></thead><tbody>")
        for comp in result["components"]:
            size = f'{_dim_text(comp["width"])} × {_dim_text(comp["height"])}'
            out.append(
                f"<tr><td>{escape(comp['label'])}</td><td class='mono'>{escape(size)}</td>"
                f"<td>{_margin_cell(comp.get('x'))}</td><td>{_margin_cell(comp.get('y'))}</td>"
                f"<td>{_badge(comp['status'], comp['status_label'])}</td><td class='small'>{escape(comp.get('note') or '')}</td></tr>"
            )
        out.append("</tbody></table>")

    # Comparison with simplified methods
    simp = result.get("simplified")
    if simp:
        out.append('<h2>与两种简化方法的对照</h2><table><thead><tr><th>方法</th><th>用同样输入得到的结论</th><th>与本工具整体判定的差异</th></tr></thead><tbody>')
        co = simp["connector_only"]
        diff_co = "会漏判：母座通过但仍有线材受阻/待复核" if co.get("misses_shield_block") else "与整体判定不冲突"
        out.append(
            f"<tr><td>仅按母座外形判断</td><td>{_badge(co['status'], co['label'])}</td><td>{escape(diff_co)}</td></tr>"
        )
        ms = simp["max_shield"]
        diff_ms = "会误报：护套实际未进入或只需局部避让，却要求一律按最宽处扩孔" if ms.get("overly_strict") else "与整体判定不冲突"
        out.append(
            f"<tr><td>按所有线中最宽护套一律扩孔</td><td>{escape(ms['label'])}</td><td>{escape(diff_ms)}</td></tr>"
        )
        out.append("</tbody></table>")

    # Cables
    if result.get("cables"):
        out.append('<h2>逐根线材校核</h2>')
        for ci, cable in enumerate(result["cables"]):
            out.append(f'<div class="card cable"><header><h3>线材：{escape(cable["id"])}</h3>{_badge(cable["status"], cable["status_label"])}</header>')
            out.append(f'<p class="small" style="margin:0 0 8px">完全插合间距 s = {_dim_text(cable["s"])} mm · 护套前缘相对壳外表面 p = d − s = {cable["front_position"]["nominal"]:.2f} mm（[{cable["front_position"]["lo"]:.2f}, {cable["front_position"]["hi"]:.2f}]）</p>')
            out.append(_svg_cross_section(result, cable, ci))
            out.append('<table style="margin-top:10px"><thead><tr><th>护套段</th><th>轴向范围（距护套前缘）</th><th>截面宽 × 高 / mm</th><th>与壳壁关系</th><th>水平余量 / mm</th><th>竖直余量 / mm</th><th>判定</th></tr></thead><tbody>')
            for seg in cable["segments"]:
                to_txt = "∞" if seg["to"] is None else f'{seg["to"]["nominal"]:.2f}'
                relation = {"definite": "穿过壳壁", "possible": "可能进入（待复核）", "no": "不经过壳壁"}[seg["overlaps_wall"]]
                out.append(
                    f"<tr><td>第 {seg['index'] + 1} 段</td><td class='mono'>{seg['from']['nominal']:.2f} – {to_txt} mm</td>"
                    f"<td class='mono'>{_dim_text(seg['width'])} × {_dim_text(seg['height'])}</td>"
                    f"<td>{escape(relation)}</td><td>{_margin_cell(seg.get('x'))}</td><td>{_margin_cell(seg.get('y'))}</td>"
                    f"<td>{_badge(seg['status'], seg['status_label'])}</td></tr>"
                )
            out.append("</tbody></table>")
            if cable.get("findings"):
                out.append('<ul class="clean small">')
                for f in cable["findings"]:
                    out.append(f"<li>{escape(f)}</li>")
                out.append("</ul>")
            if cable.get("suggestions"):
                out.append('<div class="hint small"><strong>可复核的调整建议：</strong><ul class="clean">')
                for s in cable["suggestions"]:
                    out.append(f"<li>{escape(s['text'])}</li>")
                out.append("</ul></div>")
            out.append("</div>")

    # Suggestions (component level)
    comp_sug = []
    for comp in result.get("components", []):
        for s in comp.get("suggestions", []):
            comp_sug.append(s)
    if comp_sug:
        out.append('<h2>母座 / 金属头的调整建议</h2><div class="card hint"><ul class="clean">')
        for s in comp_sug:
            out.append(f"<li>{escape(s['text'])}</li>")
        out.append("</ul></div>")

    if result.get("notes"):
        out.append('<h2>说明</h2><ul class="clean">')
        for n in result["notes"]:
            out.append(f"<li>{escape(n)}</li>")
        out.append("</ul>")

    out.append('<footer>本报告为几何计算，不构成电气、USB 合规或实物装配可靠性的证明。'
               '<br>输入尺寸的来源、测量误差与加工公差需由使用者确认；缺关键参数时不得判为通过。</footer>')
    out.append("</main></body></html>")
    return "\n".join(out)


def render_compare_html(cmp: dict, *, generated_at: str | None = None) -> str:
    when = generated_at or datetime.now().strftime("%Y-%m-%d %H:%M")
    out: list[str] = []
    out.append("<!DOCTYPE html>")
    out.append('<html lang="zh-CN"><head><meta charset="utf-8">')
    out.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    out.append("<title>改版复查对比 · USB-C 开孔适配检查</title>")
    out.append(f"<style>{_CSS}</style></head><body><main>")
    out.append("<h1>改版复查对比</h1>")
    out.append(f'<div class="sub">{escape(when)} · usbc-fit {escape(__version__)}</div>')
    if not cmp.get("ok"):
        out.append('<div class="card badbox" style="margin-top:16px"><h3>无法自动对比</h3><ul class="clean">')
        for r in cmp.get("reasons", []):
            out.append(f"<li>{escape(r)}</li>")
        out.append("</ul></div></main></body></html>")
        return "\n".join(out)

    ov = cmp["overall"]
    out.append('<div class="card" style="margin-top:16px">')
    out.append(f'<p><strong>{escape(cmp["name_before"])}</strong> {_badge(ov["before_status"], ov["before_label"])}'
               f' &nbsp;→&nbsp; <strong>{escape(cmp["name_after"])}</strong> {_badge(ov["after_status"], ov["after_label"])}')
    out.append(f' &nbsp;<span class="small">变化：{escape(ov["change"])}</span></p>')
    if cmp.get("board"):
        b = cmp["board"]
        out.append(f'<p class="small">位号：{escape(str(b.get("ref") or "—"))} · PCB：{escape(str(b.get("pcb") or "—"))}</p>')
    out.append("</div>")

    if cmp.get("changes"):
        out.append('<h2>尺寸变化</h2><table><thead><tr><th>项目</th><th>改版前</th><th>改版后</th><th>变化量</th></tr></thead><tbody>')
        for c in cmp["changes"]:
            if "before" in c:
                out.append(f"<tr><td>{escape(c['label'])}</td><td class='mono'>{_fmt(c['before'])} mm</td><td class='mono'>{_fmt(c['after'])} mm</td><td class='mono'>{c['delta']:+.3f} mm</td></tr>")
            else:
                out.append(f"<tr><td colspan='4'>{escape(c['text'])}</td></tr>")
        out.append("</tbody></table>")

    out.append('<h2>逐根线材变化</h2><table><thead><tr><th>线材</th><th>改版前</th><th>改版后</th><th>护套前缘 p / mm</th><th>改版后冲突位置</th><th>说明/建议</th></tr></thead><tbody>')
    for row in cmp["cables"]:
        sug = "；".join(s["text"] for s in row.get("suggestions", [])) or "—"
        out.append(
            f"<tr><td>{escape(row['id'])}</td><td>{_badge(row['before_status'], row['before_label'])}</td>"
            f"<td>{_badge(row['after_status'], row['after_label'])}</td>"
            f"<td class='mono'>{row['before_front_position']:.2f} → {row['after_front_position']:.2f}</td>"
            f"<td>{escape(row.get('after_location') or '—')}</td><td class='small'>{escape(sug)}</td></tr>"
        )
    out.append("</tbody></table>")
    out.append('<footer>对比以同一外壳与同一线材清单为前提；无法确认共同装配基准时拒绝自动对比。'
               '<br>本报告为几何计算，不构成实物装配可靠性的证明。</footer>')
    out.append("</main></body></html>")
    return "\n".join(out)
