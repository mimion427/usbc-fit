# Third-party notices

## easyeda/easyeda-viewer RA6E2 sample — USB-C footprint and device library records

- Source: https://github.com/easyeda/easyeda-viewer
  (`samples/RA6E2-eprj3`, fixed commit `6afb7258e8e46bd636240e8113a48a883f9488f8`)
- License: Apache License 2.0（见 `LICENSE-Apache-2.0.txt`）
- Used files in this repository: `tools/demo_assets/usbc_lib_records.txt`
  (the embedded `FOOTPRINT` and `DEVICE` records for TYPE-C 16PIN 2MD(073) /
  LCSC C2765186, extracted verbatim from `PCB2.epcb2`), which are copied into
  `examples/board-rev-a/pcb/PCB1.epcb2` and `examples/board-rev-b/pcb/PCB1.epcb2`.

Only these library records are reused. The board outline, connector placement
and the rest of the project shell were created for this repository. The
upstream sample is not modified and this repository is not endorsed by the
upstream authors. No warranty is provided by the upstream authors.

## 嘉立创 EDA / EasyEDA Pro

`--layout cli` uses the locally installed 嘉立创 EDA 专业版 (JLCEDA Pro)
command-line client to read projects through its official API. The client is
not bundled with this repository, and its use is governed by the terms of the
client itself.
