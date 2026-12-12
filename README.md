# 电池内阻测量仪（伏安法数字化）

高中物理「伏安法测电源电动势和内阻」的数字化实现：**INA226 测电压和电流，树莓派 Zero W
自动等读数稳定并记录 20 个点，电脑端最小二乘拟合出电动势 E 和内阻 r**。

拧一次电阻箱、看屏幕确认稳定，程序替你把数记完——60 个点，0 次手抄。

![U-I 散点与拟合](docs/results/run9.png)

## 原理

闭合电路欧姆定律：

```
U = E − I · r
```

改变负载电流 I，记录对应的端电压 U，做线性拟合：截距就是电动势 E，斜率的相反数
就是内阻 r。INA226 用 0.1 Ω（R100）分流电阻采样电流，同时测总线电压；多数模块的
VBUS 接在分流电阻之后，固件按 `U += I × 0.1 Ω` 补回端电压（`BUS_SENSE = "after_shunt"`）。

拟合出的 R 是**回路等效内阻**：电池内阻 + 引线/接触电阻。分流电阻已经由上面的修正
补偿掉。所以同一组电池多测几轮，R 的差别主要反映接线和接触状态——这正是数字化
记录能看清的东西（见 [实测结果](#实测结果)）。

## 系统组成

```
             ┌──────────── 12V 级电源 / 3S 电池组 ────────────┐
             │                                                │
   电池 + ──┬── INA226 VIN+ ─[0.1Ω]─ VIN− ──┬── 电阻箱 ── 电池 −
            │                              │
            └──────── INA226 VBUS ─────────┘  (VBUS 在 VIN− 侧 → 固件修正)

   树莓派 Zero W ── I2C1(3/5)  ── INA226（0x40，TI ID 0x5449/0x2260）
                └── SPI0(23/19/24) + GPIO25/24 ── SSD1306 128×64 OLED
                └── GPIO17 ── 单按键（开始 / 提前完成 / 长按撤销）
                └── GPIO22 ── LED（可选，记录时闪两下）
```

树莓派只负责采样、显示、存 JSON；**拟合不在板上做**，数据拿回电脑由 `compute/`
处理。板上代码见 [`Pi_ZeroW/`](Pi_ZeroW/)，早期用 ESP32 的版本见
[`ESP32_or_PICO/`](ESP32_or_PICO/)。

## 实测结果

`data/` 里是 2026-11-28 用**同一套 3S 21700 电池组（约 12.3 V）+ 电阻箱**连测三轮的
真实数据，每轮 20 点，`compute/main.py` 拟合（最小二乘 + MAD 残差清洗）：

| 数据 | 点数 | R（等效内阻） | E（电动势） | 剔除点 |
|---|---|---|---|---|
| `data/run9.json` | 20 | **469.0 mΩ** | 12.2798 V | 0 |
| `data/run10.json` | 20 | **437.6 mΩ** | 12.2780 V | 0 |
| `data/run12.json` | 20 | **427.5 mΩ** | 12.2763 V | 0 |
| 三轮平均 | — | **444.6 mΩ** | 12.278 V（中位数） | — |

E 三轮稳定在 12.276–12.280 V（电池弛豫中略有下降）；R 在 427–469 mΩ 之间波动，
比电池本身的直流内阻大得多——差值主要来自杜邦线、面包板和端子接触电阻。
这也是实验过程里最大的故障源（见下文「踩坑记录」）。

## 硬件清单

| 器件 | 说明 |
|---|---|
| 树莓派 Zero W | 1 GHz 单核，跑 Raspberry Pi OS；5V 独立供电 |
| INA226 模块 | 板载 R100 = 0.1 Ω 分流；I2C；出厂地址多为 0x40 或 0x44，以 `i2cdetect` 为准 |
| SSD1306 OLED | 0.96 英寸 128×64，**7 针 4-wire SPI** 版（老款 ZJY096-2864KSWEG01） |
| 轻触按键 ×1 | 一端 GPIO17，一端 GND，内部上拉 |
| LED + 330 Ω（可选） | GPIO22，记录时闪两下 |
| 电阻箱 | 改变负载电流；功率 ≥ 25 W 更稳妥 |
| 12V 电源或 3S 21700 电池组 | 回路串 2 A 保险丝；分流和回路引线 ≥ 18 AWG |

接线图（含 INA226 各脚说明）：[`docs/ina226-wiring.png`](docs/ina226-wiring.png)
（可交互版 [`docs/ina226-wiring.html`](docs/ina226-wiring.html)）。
树莓派物理引脚对照见 [`Pi_ZeroW/README.md`](Pi_ZeroW/README.md)。

> ⚠️ 电池正极绝不接树莓派任何引脚；INA226 的 GND、电池 −、树莓派 GND 必须共地。

## 快速开始

### 树莓派端（采集）

```bash
sudo raspi-config                       # Interface Options → I2C、SPI 都打开，重启
sudo apt install -y i2c-tools fonts-noto-cjk python3-pil
pip3 install smbus2 spidev

i2cdetect -y 1                          # 确认 INA226 地址，与 config.py 的 INA_ADDR 一致

cd Pi_ZeroW
python3 app.py --sim                    # 没有接硬件时先跑模拟，把显示和流程走通
python3 app.py                          # 正式采集：短按开始；稳定 2 秒自动记一点
python3 app.py --auto                   # 上电直接开始一轮
python3 monitor.py                      # 只做实时监测，每行 CSV: t_s,U_V,I_mA
```

参数都在 [`Pi_ZeroW/config.py`](Pi_ZeroW/config.py)：引脚、稳定阈值
（U 3 mV / I 1.5 mA）、标定系数 `U_GAIN`、数据目录 `PI_DATA_DIR`。

数据每记录一点就落盘到 `~/eletronic_test/data/runN.json`（可用环境变量
`PI_DATA_DIR` 改），中途断电也不丢已记录的点。

### 电脑端（拟合与出图）

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

python compute/main.py                  # 读 data/run*.json，逐轮拟合并给平均
python compute/main.py data/run9.json   # 也可以指定文件（可多个）
python compute/plot.py --file data/run9.json --out docs/results/run9.png
```

`compute/main.py` 的算法：先对全部点做一次最小二乘作基准，算残差，用
MAD（阈值下限 3 mV）标记可疑点，再用干净点重新拟合。`plot.py` 画 U-I 散点和
残差图，可疑点会圈出来。

## 数据格式

采集文件（树莓派 / ESP32 上位机同格式）：

```json
{
  "captured_at": "2026-11-28 16:43:06",
  "port": "pi",
  "device": {"sim": false, "shunt_ohms": 0.1, "addr": 64, "target": 20, "samples": 8},
  "runs": [{
    "started_at": "2026-11-28 16:41:00",
    "data": {"U0": 12.17577, "I0": 0.226087, "U1": 12.19065, "I1": 0.191275, "...": "..."},
    "n": 20,
    "file": "run9.json"
  }]
}
```

点号从 0 起，`U0/I0 … U19/I19`，与屏幕组号、终端输出一一对应。

## 踩坑记录（都写在代码注释和文档里）

- **接触不良是第一故障源**：杜邦线/面包板时通时断，表现为 `i2cdetect` 全空、
  `i2cget` 报 `Errno 5 EIO`、扫描进程挂起。每次动线都可能掉，测量前先读一次
  `monitor.py` 确认稳定。
- **INA226 模块质量参差**：三块同批次模块，一块彻底无 ACK（判定失效），一块电压通道
  +6% 系统性偏差、VBS 接 3.3V 会掉 I2C，第三块正常并做了单点标定（`U_GAIN = 1.0016`）。
  完整证据见 [`docs/ina226-lab-notes.md`](docs/ina226-lab-notes.md) 和
  [`docs/ina226-dead-module-evidence.md`](docs/ina226-dead-module-evidence.md)。
- **OLED 的 1 mm 黑边是物理边距**：ZJY096 规格书 V/A 比 A/A 每边大 1 mm，
  0.17 mm/px ≈ 6 px，不是干扰。
- **SSD1306 撕裂**：动画里的横线是无 TE 引脚的 SSD1306 刷新撕裂，降 SPI 速度反而更
  明显，只能局部刷新减轻。
- **ESP32 版的中文字库**：MicroPython 的 `array` 没有 `frombytes()`；这版固件里
  `framebuf.MONO_HLSB` 实际是高位在左，用 HLSB 画低位在左的字库会每字节镜像——必须用
  `MONO_HMSB`。详见 [`ESP32_or_PICO/README.md`](ESP32_or_PICO/README.md)。

## 视频

实验成果剪了两版 1080p 短片（源工程在 [`video/`](video/)，成片在
[Release v1.0.0](https://github.com/muchen-xi/battery-ir-meter/releases/tag/v1.0.0)）：

- [《电池内阻程序演示》72 s](https://github.com/muchen-xi/battery-ir-meter/releases/download/v1.0.0/battery-ir-program-72s.mp4)：
  程序如何替我们记录（系统架构、OLED 界面、自动记录引擎、三轮拟合结果）；
- [《电池内阻实验》70 s](https://github.com/muchen-xi/battery-ir-meter/releases/download/v1.0.0/battery-ir-physics-70s.mp4)：
  物理原理讲解版。

## 目录结构

```
Pi_ZeroW/          树莓派 Zero W 采集端（最终版固件）
ESP32_or_PICO/     早期 ESP32 版固件（手动按键记录 + 完整 GB2312 点阵字库）
compute/           电脑端拟合与绘图
data/              三轮真实测量数据（12.3V 电池组 + 电阻箱）
docs/              接线图、实验记录、坏板证据、拟合结果图
video/             两版视频的生成工程（HTML 时间轴 → Playwright 逐帧 → ffmpeg）
```

## 许可

代码以 [MIT License](LICENSE) 开源。

- `ESP32_or_PICO/ssd1306.py` 来自 [micropython-lib](https://github.com/micropython/micropython-lib)（MIT）。
- `ESP32_or_PICO/cjk16.bin` / `cjk_cps.bin` 由 `tools/build_cjk16.py` 从
  **Noto Sans SC**（SIL Open Font License 1.1）生成，可随仓库分发。
- INA226、SSD1306 的数据手册属于 TI / Solomon Systech，未随仓库分发，请到官网下载。
