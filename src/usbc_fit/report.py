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


def _svg_cross_section(result: dict, cable: dict) -> str:
    """Side-view schematic along the insertion axis for one cable."""
    base = result["baseline"]
    if not base:
        return ""
    d = base["d"]["nominal"]
    t = base["wall_thickness"]["nominal"]
    p = cable["front_position"]["nominal"]

    segs = cable["segments"]
    left_extent = 2.2
    for s in segs:
        if s["to"] is not None:
            left_extent = max(left_extent, s["to"]["nominal"] + 0.6)
    xmin = min(p - left_extent, -1.2)
    xmax = max(d, t, 0.0) + 1.5
    W, H = 880, 236
    pad = 52
    sx = (W - 2 * pad) / (xmax - xmin)

    def X(v: float) -> float:
        return pad + (v - xmin) * sx

    cy = 138
    hole_h = base["opening"]["height"]["nominal"] or 4.2
    vy = 46.0 / max(hole_h, 0.1)

    parts = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="插接截面示意">']
    wt = 24
    # wall blocks (above and below the opening)
    parts.append(f'<rect x="{X(0):.1f}" y="{cy - 46 - wt:.1f}" width="{max(t * sx, 2):.1f}" height="{wt}" fill="#cfd9df"/>')
    parts.append(f'<rect x="{X(0):.1f}" y="{cy + 46:.1f}" width="{max(t * sx, 2):.1f}" height="{wt}" fill="#cfd9df"/>')
    parts.append(
        f'<text x="{X(t / 2):.1f}" y="{cy - 46 - 8:.1f}" font-size="10.5" fill="#5b7284" text-anchor="middle">'
        f'壁厚 t={t:.2f}</text>'
    )
    # outer / inner surface lines
    for xv, label in ((0.0, "壳外表面"), (t, "壳内表面")):
        parts.append(f'<line x1="{X(xv):.1f}" y1="56" x2="{X(xv):.1f}" y2="{H - 34}" stroke="#7b93a3" stroke-dasharray="4 4" stroke-width="1"/>')
        parts.append(f'<text x="{X(xv):.1f}" y="{H - 14}" font-size="11" fill="#5b7284" text-anchor="middle">{label}</text>')
    # metal head
    mh = max(2.4 * vy, 8)
    left_metal = max(xmin + 0.2, d - 2.4)
    parts.append(
        f'<rect x="{X(left_metal):.1f}" y="{cy - mh / 2:.1f}" width="{max((d - left_metal) * sx, 4):.1f}" '
        f'height="{mh:.1f}" rx="2" fill="#cfe3f3" stroke="#3b7ea1" stroke-width="1"/>'
    )
    # connector mouth line
    parts.append(f'<line x1="{X(d):.1f}" y1="56" x2="{X(d):.1f}" y2="{H - 34}" stroke="#0b7a6b" stroke-width="1.6"/>')
    # shield segments
    colors = {
        "blocked": ("#f7c9c4", "#b42318"),
        "review": ("#f8e2b8", "#b45309"),
        "insufficient": ("#f8e2b8", "#b45309"),
        "pass": ("#cfe9da", "#15803d"),
    }
    for s in segs:
        frm = s["from"]["nominal"]
        to = s["to"]["nominal"] if s["to"] is not None else None
        x2 = X(p - frm)
        x1 = X(p - to) if to is not None else X(xmin + 0.3)
        x1 = max(x1, pad * 0.35)
        x2 = max(x2, x1 + 2)
        h_px = s["height"]["nominal"] * vy
        fill, stroke = colors.get(s["status"], ("#e2e8ec", "#5b7284"))
        parts.append(
            f'<rect x="{x1:.1f}" y="{cy - h_px / 2:.1f}" width="{max(x2 - x1, 2):.1f}" height="{h_px:.1f}" '
            f'rx="2" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>'
        )
        parts.append(
            f'<text x="{(x1 + x2) / 2:.1f}" y="{cy + h_px / 2 + 14:.1f}" font-size="10" '
            f'fill="{stroke}" text-anchor="middle">护套第 {s["index"] + 1} 段</text>'
        )
    parts.append(
        f'<text x="{X((max(left_metal, p) + d) / 2):.1f}" y="{cy - mh / 2 - 4:.1f}" font-size="10.5" '
        f'fill="#2f6f8f" text-anchor="middle">金属头</text>'
    )
    # shield front marker p
    parts.append(f'<line x1="{X(p):.1f}" y1="56" x2="{X(p):.1f}" y2="{H - 34}" stroke="#7a4b9b" stroke-width="1.2" stroke-dasharray="2 3"/>')
    # labels: d on the right side of its line, p on the left side of its line
    d_anchor = "start" if X(d) < W - 130 else "end"
    d_dx = 4 if d_anchor == "start" else -4
    parts.append(
        f'<text x="{X(d) + d_dx:.1f}" y="24" font-size="11" fill="#0b7a6b" text-anchor="{d_anchor}">'
        f'母座口 d={d:.2f}</text>'
    )
    p_anchor = "end" if X(p) > pad + 90 else "start"
    p_dx = -4 if p_anchor == "end" else 4
    parts.append(
        f'<text x="{X(p) + p_dx:.1f}" y="42" font-size="11" fill="#7a4b9b" text-anchor="{p_anchor}">'
        f'护套前缘 p={p:.2f}</text>'
    )
    # s arrow from p to d
    ya = 44
    xa, xb = X(p), X(d)
    if abs(xb - xa) > 14:
        parts.append(f'<line x1="{xa:.1f}" y1="{ya}" x2="{xb:.1f}" y2="{ya}" stroke="#7a4b9b" stroke-width="1"/>')
        for x0, sgn in ((xa, 1), (xb, -1)):
            parts.append(f'<path d="M {x0:.1f} {ya} l {sgn * 5} -3.5 l 0 7 z" fill="#7a4b9b"/>')
        parts.append(
            f'<text x="{(xa + xb) / 2:.1f}" y="{ya + 15}" font-size="10.5" fill="#7a4b9b" text-anchor="middle">'
            f's={cable["s"]["nominal"]:.2f}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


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
        for cable in result["cables"]:
            out.append(f'<div class="card cable"><header><h3>线材：{escape(cable["id"])}</h3>{_badge(cable["status"], cable["status_label"])}</header>')
            out.append(f'<p class="small" style="margin:0 0 8px">完全插合间距 s = {_dim_text(cable["s"])} mm · 护套前缘相对壳外表面 p = d − s = {cable["front_position"]["nominal"]:.2f} mm（[{cable["front_position"]["lo"]:.2f}, {cable["front_position"]["hi"]:.2f}]）</p>')
            out.append(_svg_cross_section(result, cable))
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
