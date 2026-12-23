# 演示工程（.eprj3）

本目录提供两个可查看的单板工程，均由本仓库脚本 `tools/build_demo_projects.py` 生成：

| 目录 | 说明 | USB1 参考点距左板边 |
|---|---|---:|
| `board-rev-a/` | 改版前：53.34 × 22.86 mm 圆角矩形板，USB1 在 (4.167, 11.43) mm，转角 270° | 4.167 mm |
| `board-rev-b/` | 改版后：同一块板，USB1 向内移动 0.45 mm 到 (4.617, 11.43) mm | 4.617 mm |

两版共用同一外壳基准（壳外表面在板内坐标 x = -1.308 mm，外法向朝 -X）：

- 改版前，母座口在 x = -0.808 mm，内缩距离 d = 0.50 mm；
- 改版后，母座口在 x = -0.358 mm，内缩距离 d = 0.95 mm。

## 打开与复现

用嘉立创 EDA 专业版直接打开 `board-rev-a/board-rev-a.eprj3` 或
`board-rev-b/board-rev-b.eprj3` 文件夹即可查看 PCB。仅读取数据：

```bash
PYTHONPATH=src python -m usbc_fit inspect examples/board-rev-a --pcb PCB1 --ref USB1
PYTHONPATH=src python -m usbc_fit inspect examples/board-rev-a --layout cli --pcb PCB1 --ref USB1
```

工程骨架（空白工程）由本项目创建；PCB 内嵌的 USB-C 封装/器件库记录
（TYPE-C 16PIN 2MD(073)，LCSC C2765186）取自 Apache-2.0 许可的
easyeda/easyeda-viewer RA6E2 样例，详见 `THIRD_PARTY_NOTICES.md` 与
`LICENSE-Apache-2.0.txt`。

**注意**：这些工程仅用于演示几何检查。它们没有原理图和电气连接数据，
不能直接用于打板生产；板子与外壳的配合结论也只针对输入的几何参数。
