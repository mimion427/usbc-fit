"""Command-line interface for usbc-fit."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .compare import compare_cases
from .engine import evaluate
from .model import load_case
from .board import resolve_case_board
from .report import render_compare_html, render_html


def _write_text(path: str | None, text: str) -> None:
    if not path:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _write_json(path: str | None, data) -> None:
    if not path:
        return
    _write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _print_check(result: dict) -> None:
    print(f"案例：{result['case']}")
    print(f"总体判定：{result['overall_label']}（{result['overall_status']}）")
    if result.get("first_blocking_location"):
        print(f"首个阻挡位置：{result['first_blocking_location']}")
    for msg in result.get("missing", []):
        print(f"  缺项：{msg}")
    for msg in result.get("invalid", []):
        print(f"  输入有误：{msg}")
    for msg in result.get("unsupported", []):
        print(f"  不支持：{msg}")
    base = result.get("baseline")
    if base:
        print(
            f"基准：d={base['d']['nominal']:.2f} mm，壁厚={base['wall_thickness']['nominal']:.2f} mm，"
            f"孔={base['opening']['width']['nominal']:.2f}×{base['opening']['height']['nominal']:.2f} mm，"
            f"偏心=({base['opening']['offset_x']['nominal']:.2f}, {base['opening']['offset_y']['nominal']:.2f}) mm，"
            f"目标={base['target_clearance']:.2f} mm"
        )
    for comp in result.get("components", []):
        if comp["applies"]:
            mx = comp["x"]["margin"]["nominal"] if comp.get("x") else None
            my = comp["y"]["margin"]["nominal"] if comp.get("y") else None
            print(f"  {comp['label']}：{comp['status_label']}（水平余量 {mx:.2f}，竖直余量 {my:.2f}）")
        else:
            print(f"  {comp['label']}：{comp['note']}")
    for cable in result.get("cables", []):
        p = cable["front_position"]["nominal"]
        print(f"  线材「{cable['id']}」：{cable['status_label']}（p={p:.2f} mm）")
        if cable.get("first_blocking_location"):
            print(f"    首个阻挡：{cable['first_blocking_location']}")
        for sug in cable.get("suggestions", []):
            print(f"    建议：{sug['text']}")
    for comp in result.get("components", []):
        for sug in comp.get("suggestions", []):
            print(f"  建议：{sug['text']}")


def _load_ready(path: str) -> dict:
    """Load a case file and resolve board.project references relative to it."""
    case = load_case(path)
    return resolve_case_board(case, Path(path).resolve().parent)


def cmd_check(args: argparse.Namespace) -> int:
    case = _load_ready(args.case)
    result = evaluate(case)
    _print_check(result)
    if args.json:
        _write_json(args.json, result)
        print(f"JSON 已写入：{args.json}")
    if args.html:
        _write_text(args.html, render_html(result, case))
        print(f"HTML 报告已写入：{args.html}")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    before = _load_ready(args.before)
    after = _load_ready(args.after)
    cmp = compare_cases(before, after)
    if not cmp["ok"]:
        print("无法自动对比：")
        for r in cmp["reasons"]:
            print(f"  - {r}")
    else:
        ov = cmp["overall"]
        print(f"{cmp['name_before']} → {cmp['name_after']}")
        print(f"总体：{ov['before_label']} → {ov['after_label']}（{ov['change']}）")
        for ch in cmp["changes"]:
            print(f"  变化：{ch.get('text') or ch.get('label')}")
        for row in cmp["cables"]:
            print(f"  线材「{row['id']}」：{row['before_label']} → {row['after_label']}（{row['change']}）")
            if row.get("after_location"):
                print(f"    改版后首个阻挡：{row['after_location']}")
    if args.json:
        _write_json(args.json, cmp)
        print(f"JSON 已写入：{args.json}")
    if args.html:
        _write_text(args.html, render_compare_html(cmp))
        print(f"HTML 报告已写入：{args.html}")
    return 0 if cmp["ok"] else 2


def cmd_inspect(args: argparse.Namespace) -> int:
    from .board import inspect_project

    result = inspect_project(
        args.project,
        pcb=args.pcb,
        ref=args.ref,
        layout=args.layout,
        lceda=args.lceda,
    )
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json:
        _write_text(args.json, payload + "\n")
        print(f"JSON 已写入：{args.json}")
    else:
        print(payload)
    if args.html:
        _write_text(args.html, render_inspect_html(result))
        print(f"HTML 摘要已写入：{args.html}")
    return 0 if result.get("ok") else 2


def cmd_list(args: argparse.Namespace) -> int:
    from .board import read_pcb_document

    result = read_pcb_document(args.file)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def render_inspect_html(result: dict) -> str:
    from html import escape

    out = ["<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><title>PCB 读取摘要</title>",
           "<style>body{font-family:'Microsoft YaHei',sans-serif;margin:24px;color:#173042}table{border-collapse:collapse}td,th{border:1px solid #cfd9df;padding:6px 10px;text-align:left}th{background:#eef3f6}</style></head><body>"]
    out.append(f"<h1>PCB 读取摘要：{escape(str(result.get('project') or ''))}</h1>")
    if not result.get("ok"):
        out.append("<p><strong>读取失败：</strong>" + escape(str(result.get("error"))) + "</p></main></body></html>")
        return "".join(out)
    out.append(f"<p>PCB：{escape(str(result.get('pcb') or ''))} · 位号：{escape(str(result.get('ref') or ''))} · 方法：{escape(str(result.get('method') or ''))}</p>")
    bg = result.get("board_geometry")
    if bg:
        out.append("<h2>板框与候选接口</h2>")
        out.append("<table><tr><th>项目</th><th>值</th></tr>")
        for k, v in bg.items():
            out.append(f"<tr><td>{escape(str(k))}</td><td class='mono'>{escape(json.dumps(v, ensure_ascii=False))}</td></tr>")
        out.append("</table>")
    comps = result.get("components") or []
    out.append(f"<h2>器件（{len(comps)}）</h2><table><tr><th>位号</th><th>X/mm</th><th>Y/mm</th><th>转角</th><th>层</th></tr>")
    for c in comps[:200]:
        out.append(f"<tr><td>{escape(str(c.get('ref')))}</td><td>{c.get('x_mm')}</td><td>{c.get('y_mm')}</td><td>{c.get('rotation_deg')}</td><td>{escape(str(c.get('side')))}</td></tr>")
    out.append("</table></body></html>")
    return "".join(out)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="usbc-fit",
        description="USB-C 插头与外壳开孔适配检查器（离线几何校核）",
    )
    p.add_argument("--version", action="version", version=f"usbc-fit {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("check", help="检查一个案例（JSON）并输出判定")
    sp.add_argument("case", help="案例 JSON 文件")
    sp.add_argument("--json", help="写出结果 JSON 的路径")
    sp.add_argument("--html", help="写出离线 HTML 报告的路径")
    sp.set_defaults(func=cmd_check)

    sp = sub.add_parser("compare", help="对比两版设计（改板/改孔后复查）")
    sp.add_argument("before", help="改版前案例 JSON")
    sp.add_argument("after", help="改版后案例 JSON")
    sp.add_argument("--json", help="写出对比结果 JSON 的路径")
    sp.add_argument("--html", help="写出离线 HTML 对比报告的路径")
    sp.set_defaults(func=cmd_compare)

    sp = sub.add_parser("inspect", help="只读读取嘉立创 EDA 工程中的 PCB 数据")
    sp.add_argument("project", help="含 .eprj3 的工程目录或索引文件")
    sp.add_argument("--pcb", help="目标 PCB 文档名（多板工程必须指定）")
    sp.add_argument("--ref", help="目标 USB-C 位号（如 USB1）")
    sp.add_argument("--json", help="写出读取结果 JSON 的路径")
    sp.add_argument("--html", help="写出读取摘要 HTML 的路径")
    sp.add_argument("--layout", default="static", choices=["static", "cli"],
                    help="static：直接解析 .epcb2（默认，不需启动编辑器）；cli：经 lceda-pro CLI 读取")
    sp.add_argument("--lceda", default=None, help="lceda-pro 可执行文件路径（--layout cli 时使用）")
    sp.set_defaults(func=cmd_inspect)

    sp = sub.add_parser("read-pcb", help="读取单个 .epcb2 文件并输出 JSON（开发/核对用）")
    sp.add_argument("file", help=".epcb2 文件")
    sp.set_defaults(func=cmd_list)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError, KeyError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
