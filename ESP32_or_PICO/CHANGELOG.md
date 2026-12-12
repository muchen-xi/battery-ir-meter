# 固件变更记录

## v1.0.2 — 2026-12-12

开源整理：

- `AUTO_START` 默认改为 `False`：上电待机，按 START 开始（原来默认上电直接开跑）
- 字库改用 **Noto Sans SC**（OFL 1.1）重新生成，`build_cjk16.py` 增加
  `--font / --index / --threshold` 参数，可指定任意 CJK 字体
- 旧的模拟样本 `compute/sample_data.json` 退役，改为仓库 `data/run9.json`
  真实数据；拟合脚本支持直接读采集器格式

## v1.0.1 — 2026-11-27

数据点编号改为 **0 起**（程序员下标习惯），和屏幕组号、串口 `n`、JSON 键号一致。

- `runN.json` 的键从 `U1/I1` 改为 `U0/I0 … U19/I19`（仍是 20 个点）
- 串口 `pt`/`undo` 事件的 `n` 从 0 开始，采满条件是 `n` 到达 20
- 样本数据 `compute/sample_data.json` 同步改为 `U0…U19`

## v1.0.0 — 2026-11-27

首个可用版本，对应 `main.py` 头部标注的 v1.0.0。

### 功能

- ESP32 + INA226（R100，0.1Ω 分流）伏安法采集，SSD1306 128×64 SPI 显示
- 手动确认式记录：实时显示 U/I，读数稳定后按 START 记录，屏幕提示“已记录”
- 20 点自动结束，NEXT 可提前完成，PREV 撤销上一个点
- 板上存 `runN.json`，数据按 `U1/I1 … U20/I20` 逐点标注
- 串口 JSONL 输出：`boot / live / run / pt / undo / done` 事件
- INA226 不在线时自动进入模拟模式（`sim: true`）
- 完整 GB2312 中文点阵字库（6763 字），运行时按码点查表，加界面文字无需重新生成
- 上位机采集器 `tools/log_serial.py`：JSONL → 结构化 JSON，`live` 只做终端预览

### 数据格式

- 板上 `runN.json`：`meta` + `data`（`U1/I1` 键）
- 上位机 `measure_*.json`：`captured_at / port / device / runs[]`
- `compute/sample_data.json`：同格式模拟数据（12V、36.2mΩ、20 点）

### 不包含

- 拟合：板上和上位机都不做，数据交回 `compute/` 自己写。
