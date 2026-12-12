# 电池内阻测量 (伏安法) — ESP32 + INA226 + SSD1306

高中伏安法实验的数字化版本：INA226 测端电压和电流，手动拧电阻箱，看屏幕/上位机
读数稳定后按按钮确认记录一个点。数据以 JSON 形式从串口送出、并存在板载 flash 里。
拟合不在板上做，数据取回电脑后自己算。

```
                    ┌── VBUS 飞线(可选, 推荐) ──┐
   电池 + ──┬── INA226 VIN+ ─[0.1Ω]─ VIN− ──┬── 负载(电阻箱/水泥电阻) ── 电池 −
            │                              │
            └──────────── INA226 VBUS ─────┘   (多数模块出厂 VBUS 接在 VIN− 一侧)

   ESP32 ── I2C(21/22) ── INA226
         └─ SPI(18/19,14,13,2) ── SSD1306 128x64（装反 180°，固件翻转）
         └─ GPIO 4/26/27 ── 三个按键（与 SIM800 共用，不用蜂窝时无影响）
```

## 文件

| 文件 | 说明 |
|---|---|
| `main.py` | 固件主程序：界面、按键采集流程、JSON 输出、板载存档 |
| `ina226.py` | INA226 驱动（MicroPython，I2C，连续转换 + 硬件平均） |
| `ssd1306.py` | OLED 驱动（micropython-lib 的 SPI 版，MIT 许可） |
| `cjkfont.py` | 完整 GB2312 点阵字库的运行时查找（二分 + 按需读 flash） |
| `cjk16.bin` | 6763 个汉字的 16×16 字形，每字 32 字节，共 216KB |
| `cjk_cps.bin` | 码点表（uint16 小端），第 i 项对应字形偏移 i×32，共 13KB |
| `tools/build_cjk16.py` | 用 Noto Sans SC（OFL）或任意 CJK 字体生成上面两个字库文件，PC 上运行，需要 Pillow |
| `tools/log_serial.py` | PC 端串口采集器：JSONL → 结构化 JSON 文件，需要 pyserial |

## 接线

| 模块 | 引脚 | ESP32 |
|---|---|---|
| INA226 | VCC | 3V3 |
| INA226 | GND | GND |
| INA226 | SDA | GPIO 21 |
| INA226 | SCL | GPIO 22 |
| INA226 | A0/A1 | GND（地址 0x40） |
| SSD1306 | SCK / MOSI / CS | GPIO 18 / 19 / 14 |
| SSD1306 | DC / RES | GPIO 13 / 2（屏装反 180°，固件 `OLED_FLIP` 翻转） |
| 按键 START / PREV / NEXT | — | GPIO 4 / 26 / 27（另一端接 3V3，内部下拉） |

电池回路：`电池+ → INA226 VIN+ → [0.1Ω 分流] → VIN− → 负载 → 电池−`。

**VBUS 接法决定要不要修正**：多数 INA226 模块把 VBUS 连在分流之后的 VIN− 上，
此时读到的是负载电压，固件默认按 `BUS_SENSE = "after_shunt"` 自动补 `I×0.1Ω`。
若把 VBUS 单独飞线到电池正极（推荐，无修正误差），把 `main.py` 里改成
`BUS_SENSE = "battery"`。

## 部署（ESP32，不是 PiManager）

PiManager 是 SSH 管理树莓派的工具，管不了 ESP32。ESP32 用 USB 串口：

```bash
# 1. 刷 MicroPython 固件（首次或换版本）
esptool --chip esp32 --port COM5 erase_flash
esptool --chip esp32 --port COM5 write_flash -z 0x1000 esp32-*.bin

# 2. 上传本目录的文件（mpremote 或 Thonny），两个字库文件约 230KB
cd ESP32_or_PICO
mpremote connect COM5 cp ssd1306.py  :ssd1306.py
mpremote connect COM5 cp cjkfont.py  :cjkfont.py
mpremote connect COM5 cp cjk16.bin   :cjk16.bin
mpremote connect COM5 cp cjk_cps.bin :cjk_cps.bin
mpremote connect COM5 cp ina226.py   :ina226.py
mpremote connect COM5 cp main.py     :main.py

# 3. 复位后自动运行 main.py（默认上电待机等按键；AUTO_START = True 则上电直接开跑）
```

## 操作

| 屏幕 | START | PREV (26) | NEXT (27) |
|---|---|---|---|
| 待机（实时 U/I） | 开始一轮采集 | — | — |
| 采集（第 n/20 组，n 从 0 起） | 记录当前读数 | 撤销上一个点 | 提前完成并保存 |
| 完成 | 开始新一轮 | 翻页 | 翻页 |

采集时全程手动：拧电阻箱 → 看屏幕或上位机的实时读数（串口约 2Hz 输出
`live` 事件）→ 读数稳了按 START → 固件瞬时取 8 次读数去极值平均 → 屏幕显示
`已记录` 和该点的 U、I → 继续下一组。采满 20 组（或按 NEXT）自动存
`runN.json`，完成页显示点数、文件名，第二页是 U-I 散点小图。
屏幕上的组号、串口 `pt` 事件里的 `n`、JSON 里的键号是同一个数，**从 0 起**
（0 … 19）。

取回板上文件：

```bash
mpremote connect COM5 cp :run1.json .
```

`runN.json` 里的数据是**逐点编号**的，编号从 0 起，每个值都有自己的名字：

```json
{
  "meta": {"sim": false, "shunt_ohms": 0.1, "cal": 2048, "avg": 16,
           "conv_us": 1100, "target": 20, "count": 20,
           "samples": 8, "gap_ms": 40},
  "data": {
    "U0": 11.9962, "I0": 0.100541,
    "U1": 11.99436, "I1": 0.140724,
    "U2": 11.99393, "I2": 0.179459
  }
}
```

仓库 `data/run9.json` 是树莓派版采的真实数据，格式同这里的采集文件
（`runs[].data` 里是 `U0/I0…`）；没有硬件时也可以用 `--sim` 模拟模式把整条链路先走通。

## 串口协议（JSONL，115200）

```
{"ev":"boot","sim":false,"shunt_ohms":0.1,"addr":64,"cal":2048,"avg":16,
 "conv_us":1100,"target":20,"samples":8,"gap_ms":40}
{"ev":"live","U":11.99620,"I":0.100541}
{"ev":"run","sim":false}
{"ev":"pt","n":0,"U":11.99620,"I":0.100541}
{"ev":"undo","n":0}
{"ev":"done","n":20,"file":"run1.json"}
```

PC 端采集并整理成结构化文件（`live` 只显示在终端，不进文件）：

```bash
pip install pyserial
python ESP32_or_PICO/tools/log_serial.py --port COM5
# → data/measure_20261127_213000.json  （runs[].data 是 U0/I0 键）
```

## 中文字库

用的是完整 GB2312 点阵（6763 字，16×16，和经典 HZK16 一个路子），字形由
**Noto Sans SC**（SIL Open Font License 1.1）生成，可以随仓库分发。
不是手工挑字：`cjk16.bin` 里所有字形按码点排序，`cjk_cps.bin` 是排序后的码点表，
设备上二分查找码点后直接 seek 读 32 字节字形，最近的 120 个字有内存缓存。
**界面里想加任何 GB2312 汉字都不用重新生成字库**；只有超出 GB2312 的生僻字会显示 `?`。

需要换字体或改阈值时，在 PC 上重新生成（需要 Pillow）：

```bash
python ESP32_or_PICO/tools/build_cjk16.py                    # 自动找 Noto / 文泉驿 / 宋体
python ESP32_or_PICO/tools/build_cjk16.py --font C:/path/to/CJK.ttf --threshold 100
```

> 用商业字体（宋体、微软雅黑等）生成的点阵再公开发布可能有版权风险，
> 换字体前先确认许可。

## INA226 配置

- 分流 0.1Ω：满量程 ±819.2mA，电流分辨率 25µA，校准寄存器 **CAL = 2048**。
  换 R010（0.01Ω）：满量程 ±8.192A，分辨率 250µA，CAL 仍是 2048。
- `AVG = 16`，分流/总线各 1.1ms 转换 → 单次更新约 35ms；按确认时取 8 次读数，
  去掉最大最小各两个再平均（约 0.3 秒）。
- 没有 INA226 时固件自动进入**模拟模式**（屏幕右上角 SIM，JSON 里 `"sim": true`），
  可以用假数据把整条链路先调通；芯片到了不用改代码。

## 安全

12V + 36mΩ 的电池组理论短路电流约 330A，16V 组约 440A：

- 电池回路串 2A 保险丝；
- 分流和回路引线 ≥18AWG，端子拧紧，不要过面包板；
- 负载电阻按 ≥25W 选（12V 下 20Ω 满载约 7W，16V 下约 13W）。
