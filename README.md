# USB-C 插头与外壳开孔适配检查器（usbc-fit）

`#嘉立创EDA AI生态热身赛`

在嘉立创 EDA 里改完一块板，原来的壳还能不能用？同一个 USB-C 接口，换一根线就可能被外壳挡住。
**usbc-fit** 读取嘉立创 EDA 专业版工程中的板框、位号和母座参考坐标，结合你确认的母座口偏置、外壳壁厚/开孔与每根线材的实测尺寸，
逐根判断插头能否插到底、最先卡在哪里、还差多少，并在改板或改孔后复用同一套基准复查。

工具是**本地离线命令行程序**（Python 标准库，无第三方依赖）。核心几何计算不依赖大模型。

> 本工具只做给定几何下的壳壁适配检查，不证明电气连通、USB 合规或整机装配可靠性；未做实物试装的结果只标注为几何计算。

---

## 1. 它解决什么问题

- 板子装进外壳后，较宽的 USB-C 塑胶护套会顶在孔口，而只按金属头或母座开口检查看不出来。
- 有些线虽然护套很宽，但插到底时护套前缘仍留在壳外，**并不需要**把孔一律按最宽护套放大。
- 板子改版后母座向壳内退了几十分之一毫米，原本能用的线可能突然插不到底。
- 尺寸只有标称值、或带公差时，结论可能是“临界待复核”，而不是简单的能/不能。

usbc-fit 围绕两个量判断：

- `d`：壳外表面沿插接方向向内到母座口的**有符号距离**（内缩为正）；
- `s`：无壳、完全插合时，母座口到塑胶护套最前端的距离（每根线单独测）。

护套前缘相对壳外表面的位置为 `p = d − s`：`p > 0` 表示护套有一段必须进入孔口，`p < 0` 表示停在壳外。

---

## 2. 快速开始

环境要求：Python ≥ 3.10（Windows / Linux / macOS 均可）。无需安装任何 pip 依赖。

```bash
# 在仓库根目录直接运行（也可以 pip install -e . 后使用 usbc-fit 命令）
python -m usbc_fit --help

# 检查一个案例，生成离线 HTML 报告和 JSON 结果
PYTHONPATH=src python -m usbc_fit check cases/demo/demo1-swap-lines.json \
  --html my-report.html --json my-result.json

# 对比改版前后（同一外壳、同一批线材）
PYTHONPATH=src python -m usbc_fit compare cases/demo/demo3-rev-a.json cases/demo/demo3-rev-b.json \
  --html compare.html --json compare.json

# 只读读取嘉立创 EDA 工程中的板框与候选 USB-C 接口
PYTHONPATH=src python -m usbc_fit inspect examples/board-rev-a --pcb PCB1 --ref USB1
```

Windows 下也可以用 `python -m usbc_fit`（设置 `PYTHONPATH=src`），或 `pip install -e .` 之后直接运行 `usbc-fit`。

`inspect` 默认使用 **static** 模式，直接离线解析 `.epcb2` 文本，不需要启动编辑器，也不写回工程。
如果你已安装嘉立创 EDA 专业版桌面端（≥ 4.1.70），可用 `--layout cli` 通过官方 CLI 以只读方式打开工程读取：

```bash
python -m usbc_fit inspect <含 .eprj3 的工程目录> --layout cli --pcb PCB1 --ref USB1
```

CLI 模式会使用 `lceda-pro open --headless` 创建隐藏会话，读取完成后自动 `session close --destroy`。
`lceda-pro` 路径可用 `--lceda` 指定或设置环境变量 `LCEDA_PRO_EXE`。多板工程必须用 `--pcb` 指定目标，
多个候选 USB-C 接口必须用 `--ref` 指定位号，否则工具只列出候选并要求确认，不会猜选。

---

## 3. 三个演示案例

演示使用 `examples/board-rev-a` 与 `examples/board-rev-b` 两个可查看的 `.eprj3` 工程
（自建工程骨架，USB-C 封装/器件记录来源与许可见 [examples/README.md](examples/README.md) 与
[examples/THIRD_PARTY_NOTICES.md](examples/THIRD_PARTY_NOTICES.md)）。案例 JSON 在 `cases/demo/`，
它们通过 `board.project` 直接从工程读取板框和 USB1 的位置/转角，只把用户确认过的母座口偏置、朝向和外壳基准写在案例里。

### 演示 1：换线

固定同一块板、同一外壳（d = 0.50 mm，开孔 10.00 × 4.20 mm，壁厚 1.20 mm，目标单边间隙 0.10 mm），
一次录入三根线：

| 线材 | s / mm | 护套宽 × 高 / mm | 护套前缘 p = d − s | 结果 |
|---|---:|---|---:|---|
| 细线 | 0.25 | 9.40 × 3.70 | 0.25（进入 0.25） | 满足目标：水平 0.20，竖直 0.20 |
| 宽线 A | 0.80 | 11.00 × 4.80 | −0.30（停在壳外 0.30） | 满足目标：护套无需进入孔口 |
| 宽线 B | 0.25 | 11.00 × 4.80 | 0.25（需进入 0.25） | 确定受阻：水平 −0.60，竖直 −0.35 |

报告同时给出两种常见简化方法的对照：

- 仅按母座外形判断会认为三根线都可用，漏掉宽线 B；
- 按最宽护套一律扩孔会要求 11.40 × 5.10 mm，对宽线 A 是过度要求。

```bash
PYTHONPATH=src python -m usbc_fit check cases/demo/demo1-swap-lines.json --html demo1.html
```

### 演示 2：改孔

沿用宽线 B：

- `demo2-width-only.json`：只把孔宽加到 11.40 mm → 水平余量 0.10，竖直仍为 −0.35，**仍然受阻**；
- `demo2-both-axes.json`：改为 11.40 × 5.10 mm → 水平、竖直均 0.10，**名义模型满足目标**。

```bash
PYTHONPATH=src python -m usbc_fit check cases/demo/demo2-width-only.json
PYTHONPATH=src python -m usbc_fit check cases/demo/demo2-both-axes.json
```

### 演示 3：改板复查

`board-rev-a` → `board-rev-b`：USB1 向内移动 0.45 mm，同一外壳基准下 d 从 0.50 mm 变为 0.95 mm。
宽线 A 从“停在壳外 0.30 mm”变为“需进入 0.15 mm”，转为受阻。

```bash
PYTHONPATH=src python -m usbc_fit compare cases/demo/demo3-rev-a.json cases/demo/demo3-rev-b.json --html compare.html
```

对比结果会列出 d 的变化量（+0.45 mm）、每根线改版前后的状态、首个冲突位置以及可复核的调整建议。
另外 `demo3-tolerance.json`（d=0.50±0.05，s=0.51±0.03）演示公差跨界时的“临界待复核”，
`demo3-missing-baseline.json` 演示缺少安装基准时拒绝自动对比。

已生成的离线报告样例在 [docs/reports/](docs/reports/)（直接双击 HTML 即可离线查看）。
项目介绍视频（约 3 分 25 秒，中文神经语音旁白）：
[GitHub Release 在线播放/下载](https://github.com/snoopy427/mimion/releases/tag/v0.1.0-demo) ·
[直链 MP4](https://github.com/snoopy427/mimion/releases/download/v0.1.0-demo/usbc-fit-demo.mp4) ·
[仓库内备份](docs/media/usbc-fit-demo.mp4)（发布说明含 `#嘉立创EDA AI生态热身赛`）。

---

## 4. 判定规则

所有长度单位为毫米。壳壁占据轴向区间 `[0, t]`（`0` 为壳外表面，`t` 为壁厚）。
仅支持水平直插、平直壳壁、矩形通孔。

1. **母座先挡**：母座口截面也按开孔校核。水平单边余量 = `(孔宽 − 母座宽) / 2 − 水平偏心`，竖直同理。
   母座口在壁厚内侧（`d ≥ t`）时不经过孔口，跳过该项。
2. **金属头**：始终需要通过孔口，按金属头外包矩形校核双向余量。
3. **护套分段**：每段记录距护套前缘的起止位置 `[from, to]` 与截面宽高。
   第 i 段在壳坐标中的轴向范围是 `[p − to, p − from]`，只有与 `[0, t]` 有交叠时（即该段实际进入壳壁）才校核它的双向余量。
   宽的护套段若整段位于壳外，就不会与孔口冲突。
4. **判定分级**：
   - `确定受阻`：余量上界 `< 0`（存在几何重叠）或护套必然进入且超限；
   - `临界待复核`：公差区间跨越 0 或跨越目标、护套前缘 `p` 公差跨越 0、或轴向零余量；
   - `余量不足（未达目标）`：余量非负但低于目标单边间隙；
   - `满足设定余量`：所有适用校核项均达到目标；
   - `缺数据（待补测）` / `输入有误` / `超出支持范围`：不猜默认值，缺关键参数不得判为通过。
5. **公差**：尺寸可写成数字、`{"nominal": x, "tol": t}`、`{"nominal": x, "tol_plus": a, "tol_minus": b}` 或 `[lo, hi]`。
   工具用区间运算给出最不利余量；只要区间低于目标或跨过阈值，就不会报“满足”。
6. **方向与平移**：板内坐标由 `board.connector` 与 `board.outline` 计算。旋转角等价（如 `-90°` 与 `270°`）；
   板与外壳基准同步平移时结果不变；只移动板而保持壳基准不动时 `d` 会变化并重新计算。
7. **简化方法对照**：报告附带“仅按母座外形判断”和“按最宽护套一律扩孔”两种简化方法在同一输入下的结论差异。

每根线、每个适用部件都输出名义值、最不利区间、判定依据与可复核的建议尺寸（例如“孔宽需 ≥ 11.40 mm，当前 10.00，增加 1.40”或“d 需 ≤ 0.80 mm”）。

---

## 5. 案例 JSON 格式

顶层字段：

| 字段 | 说明 |
|---|---|
| `schema` | 固定为 `usbc-fit-case/v1` |
| `name` / `description` | 案例名与说明 |
| `units` | 固定为 `mm` |
| `assembly` | 装配与开孔参数（见下） |
| `connector` | 母座口/插头形式参数：`plug_style: "straight"`、`mouth_width`、`mouth_height` |
| `metal_head` | 金属头外包矩形 `width`、`height` |
| `cables[]` | 线材列表：`id`、`s`、`shield.segments[]`（每段 `from`、`to`、`width`、`height`；`to: null` 表示无限长） |
| `board` | 可选：从工程取数与板内几何（见下） |

`assembly`：

```json
{
  "d": 0.50,
  "wall": {"type": "flat", "thickness": 1.20},
  "opening": {"shape": "rect", "width": 10.00, "height": 4.20, "offset_x": 0.10, "offset_y": 0.05},
  "target_clearance": 0.10
}
```

`d` 可以直接给（可带公差），也可以省略而从 `board` 几何换算。

`board` 支持两种写法：

```json
{
  "project": "../../examples/board-rev-a",
  "pcb": "PCB1",
  "ref": "USB1",
  "layout": "static",
  "connector": {
    "mouth_offset_local": [0.0, -4.975],
    "facing_local": [0.0, -1.0]
  },
  "shell_outer_surface": {"point": [-1.308, 11.43], "outward_normal": [-1.0, 0.0]}
}
```

- `project` 指向含 `.eprj3` 的工程目录（相对路径按案例文件所在目录解析），工具调用 `inspect` 自动填入母座坐标、转角与板框；
  也可以完全不写 `project`，直接在 `board.connector` 中给 `x`、`y`、`rotation_deg` 和 `board.outline`。
- `mouth_offset_local`：封装参考原点到母座口中心的本地偏置向量（由器件图/实测确认，**不能用母座总长直接加减**）；
- `facing_local`：本地坐标下母座口朝向（朝板外）；
- `shell_outer_surface`：外壳外表面平面（板内坐标的一点与外法向），由此换算 `d = (母座口 − 壳面点)·(−外法向)`；
- 若 `board` 与 `assembly.d` 同时给出，以 `assembly.d` 为准（便于单独做 d 的公差算例）。

`cables[].shield.segments[]` 支持分段护套，例如前 0.40 mm 窄、后段宽：

```json
[
  {"from": 0.0, "to": 0.40, "width": 9.40, "height": 3.70},
  {"from": 0.40, "to": null, "width": 11.00, "height": 4.80}
]
```

---

## 6. 嘉立创 EDA 接入

`usbc-fit inspect` 只读提取：

- 板框：`layer 11` 上的板框路径（矩形 `R` 或多边形 `L`），换算为 mm 并给出外接矩形；
- 器件：位号、参考坐标、层面（顶层/底层）、转角、封装名、器件名、制造商料号、商城料号；
- 候选 USB-C 接口按器件/封装名称与料号关键词列出来，必须由使用者确认或 `--ref` 指定；
- 母座封装原点到四条板边的轴向距离，用于与器件图交叉核对母座口偏置。

两种读取方式：

| 方式 | 说明 | 需要的环境 |
|---|---|---|
| `--layout static`（默认） | 直接解析 `.epcb2` 文本，按 `CANVAS.originX/originY` 把坐标换算为 mm | 无 |
| `--layout cli` | `lceda-pro open --headless` + 官方编辑器 API 读取，结束时关闭隐藏会话 | 嘉立创 EDA 专业版 ≥ 4.1.70 |

**不写回原工程；不包含网络请求；不上传工程数据。**

---

## 7. 测试与验收

13 组手算验收用例（`cases/acceptance/`）与演示案例的自动化测试：

```bash
python -m unittest discover -s tests -v
```

完整手算基准、期望结果和本工具实际输出见 [docs/验收表.md](docs/验收表.md)。
测试覆盖：细线/宽护套/分段护套、只加宽孔 vs 双向改孔、改板后退 0.45 mm 与还原、公差跨界、
母座先挡、轴向零余量、缺 s/方向/安装基准、方向等价与平移、以及圆角孔/弯头/斜壁/多板未选等不支持输入。

计算精度目标：对明确支持的解析几何样例与独立手算值相差不超过 0.01 mm。该数字只约束程序计算误差，不代表打印或装配精度。

---

## 8. 项目结构

```
src/usbc_fit/
  engine.py     几何校核引擎（区间运算、分段护套、判定与建议）
  model.py      案例加载与校验（缺项/无效/不支持精确列出）
  compare.py    改版复查对比
  board.py      .epcb2 静态解析、候选接口识别、board.project 解析
  lceda.py      lceda-pro CLI 只读会话封装
  report.py     离线 HTML 报告（内联 SVG 截面示意）
  cli.py        命令行入口：check / compare / inspect / read-pcb
cases/acceptance/  13 组手算验收用例（JSON）
cases/demo/        三个演示案例（JSON）
examples/          两个可查看的 .eprj3 演示工程
docs/reports/      已生成的离线 HTML 报告样例
tools/             用例与演示工程生成脚本、演示资产
tests/             自动化测试
```

---

## 9. 已知限制

首版**只支持**：水平直插头、平直壳壁、矩形通孔、简单矩形/圆角矩形板框直边、护套分段矩形截面。

以下情况会明确报 `超出支持范围` 或要求人工确认，不会套用结果：

- 弯头/斜插、沉孔、圆角孔、圆形孔、斜壁/曲面壳体、圆角影响直边判定以外的任意三维外壳；
- 工程中有多个 PCB 未指定目标、有多个候选 USB-C 接口未指定位号；
- 器件名称不含常见 USB-C 关键词且未用 `--ref` 指定。

不会自动猜测的输入：缺 `s`、缺接口方向、缺安装基准、缺开孔/壁厚/偏心等任何关键尺寸，都会精确列在报告的“需要补充”里，
整体判定为 `缺数据（待补测）`；缺安装基准时 `compare` 直接拒绝自动对比。

其他限制：

- 板内坐标由文件/API 读取，但母座口相对封装原点的偏置、外壳外表面位置必须由使用者依据器件图和实物确认；
- 不同批次线材的护套尺寸、装配公差需使用者自行给出；未给出公差的结论只代表名义值；
- 未做实物试装时，所有结果只是几何计算。
- 本项目尚未完成实物试装记录（如后续补充会单独标注“实测”与“几何计算”）。

---

## 10. 许可

本项目代码与文档采用 MIT 许可（见 [LICENSE](LICENSE)）。
`examples/` 中复用的 USB-C 封装/器件库记录来自 Apache-2.0 许可的 easyeda/easyeda-viewer RA6E2 样例，
详见 [examples/THIRD_PARTY_NOTICES.md](examples/THIRD_PARTY_NOTICES.md)。
