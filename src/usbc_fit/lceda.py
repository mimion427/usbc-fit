"""Thin wrapper around the JLCEDA / EasyEDA Pro command-line client.

The CLI is only needed for ``usbc-fit inspect --layout cli``.  The default
``--layout static`` parses the ``.epcb2`` source directly with no editor.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_ENV_EXE = "LCEDA_PRO_EXE"
_DEFAULT_PATHS = [
    r"D:\Program Files\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\lceda-pro\lceda-pro.exe",
    r"D:\Program Files\easyeda-pro\easyeda-pro.exe",
    r"C:\Program Files\easyeda-pro\easyeda-pro.exe",
]


class LcedaError(RuntimeError):
    """Raised when the CLI is missing or a command fails."""


def find_lceda(explicit: str | None = None) -> str:
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env_value = os.environ.get(_ENV_EXE)
    if env_value:
        candidates.append(env_value)
    for name in ("lceda-pro", "easyeda-pro"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    candidates.extend(_DEFAULT_PATHS)
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    raise LcedaError(
        "未找到 lceda-pro 命令：请安装嘉立创 EDA 专业版（≥4.1.70），"
        "或用 --lceda 指定 lceda-pro.exe，或设置环境变量 LCEDA_PRO_EXE"
    )


def _run_json(cmd: list[str], timeout_s: float) -> dict:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise LcedaError(f"lceda-pro 超时（{timeout_s:.0f}s）：{exc}") from exc
    out = (proc.stdout or "").strip()
    if not out:
        err = (proc.stderr or "").strip()
        raise LcedaError(f"lceda-pro 没有输出（退出码 {proc.returncode}）：{err[:400]}")
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        start = out.find("{")
        if start >= 0:
            try:
                return json.loads(out[start:])
            except json.JSONDecodeError:
                pass
        raise LcedaError(f"无法解析 lceda-pro 输出：{out[:400]}")


def _envelope(res: dict, what: str):
    if not res.get("ok"):
        err = res.get("error") or {}
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise LcedaError(f"{what} 失败：{msg or res}")
    return res.get("value")


class LcedaSession:
    """A headless editor session created by ``lceda-pro open``."""

    def __init__(self, exe: str, project_path: str | Path, timeout_s: float = 120.0):
        self.exe = exe
        self.project_path = str(project_path)
        self.timeout_s = timeout_s
        self.session_id: str | None = None

    def __enter__(self) -> "LcedaSession":
        res = _run_json(
            [self.exe, "open", "--path", self.project_path.replace("\\", "/"), "--headless"],
            self.timeout_s,
        )
        value = _envelope(res, "打开工程")
        self.session_id = value["sessionId"]
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if not self.session_id:
            return
        try:
            _run_json(
                [self.exe, "session", "close", "--session", self.session_id, "--destroy"],
                30.0,
            )
        except Exception:
            # Closing is best effort; never mask the original error.
            pass
        finally:
            self.session_id = None

    def invoke(self, code: str, timeout_ms: int = 90000):
        if not self.session_id:
            raise LcedaError("会话尚未打开")
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".js", delete=False, encoding="utf-8"
        )
        try:
            tmp.write(code)
            tmp.close()
            res = _run_json(
                [
                    self.exe,
                    "invoke",
                    "--session",
                    self.session_id,
                    "--code-file",
                    tmp.name,
                    "--timeout",
                    str(int(timeout_ms)),
                ],
                timeout_ms / 1000.0 + 40.0,
            )
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
        return _envelope(res, "调用编辑器接口")


_WAIT_READY_JS = """
let ready = false;
for (let i = 0; i < 40 && !ready; i++) {
  ready = await eda.dmt_Project.waitForReady(undefined, 3000);
  if (!ready) await new Promise(r => setTimeout(r, 1000));
}
if (!ready) throw new Error('工程在等待时间内未就绪');
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
return { pcbs: (pcbs || []).map(p => ({ name: p.name, uuid: p.uuid })) };
"""


def _read_pcb_js(uuid: str) -> str:
    u = json.dumps(uuid)
    return f"""
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const target = (pcbs || []).find(p => p.uuid === {u});
if (!target) throw new Error('找不到指定的 PCB 文档');
const tab = await eda.dmt_EditorControl.openDocument(target.uuid);
if (!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab, 60000))) {{
  throw new Error('PCB 文档未在等待时间内就绪');
}}
const cur = await eda.dmt_Pcb.getCurrentPcbInfo();
if (!cur || cur.uuid !== target.uuid) throw new Error('当前活动的 PCB 与目标不一致');
const parts = (await eda.pcb_PrimitiveComponent.getAll()) || [];
const safe = (fn, dflt) => {{ try {{ const v = fn(); return (v === undefined) ? dflt : v; }} catch (e) {{ return dflt; }} }};
const comps = parts.map(p => {{
  const fp = safe(() => p.getState_Footprint(), null);
  const comp = safe(() => p.getState_Component(), null);
  const devName = (comp && comp.name && typeof comp.name === 'object') ? (comp.name.name || null) : (comp && comp.name) || null;
  return {{
    ref: safe(() => p.getState_Designator(), null),
    x: safe(() => p.getState_X(), null),
    y: safe(() => p.getState_Y(), null),
    rotation_deg: safe(() => p.getState_Rotation(), null),
    layer: safe(() => p.getState_Layer(), null),
    footprint: fp ? fp.name || null : null,
    device: devName,
    manufacturer: safe(() => p.getState_Manufacturer(), null),
    manufacturer_part: safe(() => p.getState_ManufacturerId(), null),
    supplier: safe(() => p.getState_Supplier(), null),
    supplier_part: safe(() => p.getState_SupplierId(), null),
  }};
}});
const pls = (await eda.pcb_PrimitivePolyline.getAll()) || [];
const outlines = [];
for (const pl of pls) {{
  if (pl.getState_Layer() !== 11) continue;
  const id = pl.getState_PrimitiveId();
  const detail = await eda.pcb_PrimitivePolyline.get(id);
  let path = null;
  try {{ path = detail.getState_Polygon().getSource(); }} catch (e) {{ path = null; }}
  outlines.push({{ id, path }});
}}
const pcb = {{ name: target.name, uuid: target.uuid }};
return {{ pcb, comps, outlines }};
"""


def list_pcbs_via_cli(project: str | Path, lceda: str | None = None) -> list[dict]:
    exe = find_lceda(lceda)
    with LcedaSession(exe, project) as sess:
        value = sess.invoke(_WAIT_READY_JS, 180000)
    return value.get("pcbs", [])


def read_pcb_via_cli(project: str | Path, pcb_name: str, lceda: str | None = None) -> dict:
    """Read one PCB document through the running editor API (read-only)."""
    exe = find_lceda(lceda)
    with LcedaSession(exe, project) as sess:
        value = sess.invoke(_WAIT_READY_JS, 180000)
        pcbs = value.get("pcbs", [])
        target = next((p for p in pcbs if p.get("name") == pcb_name), None)
        if target is None:
            names = ", ".join(p.get("name", "?") for p in pcbs)
            raise LcedaError(f"找不到 PCB 文档 {pcb_name!r}；工程中的 PCB 有：{names}")
        value = sess.invoke(_read_pcb_js(target["uuid"]), 120000)
    return value
