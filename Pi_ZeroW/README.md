# 电池内阻实验 — 树莓派 Zero W 版

和 `ESP32_or_PICO/` 做同一件事：INA226 测端电压和电流，读数连续稳定后自动记录
一个点，采满 20 点存成 JSON。**拟合不在树莓派上做**，数据回电脑用 `compute/`
处理。这是最终在实验里跑通的一版。

## 接线（物理引脚，BCM 编号）

| 模块 | 引脚 | 树莓派物理脚 | BCM |
|---|---|---|---|
| INA226 | VCC | 1 (3V3) | — |
| INA226 | GND | 6 (GND) | — |
| INA226 | SDA | 3 | GPIO2 |
| INA226 | SCL | 5 | GPIO3 |
| SSD1306 | VCC | 17 (3V3) | — |
| SSD1306 | GND | 9 (GND) | — |
| SSD1306 | SCK / D0 | 23 | GPIO11 (SCLK) |
| SSD1306 | SDA / MOSI | 19 | GPIO10 (MOSI) |
| SSD1306 | CS | 24 | GPIO8 (CE0) |
| SSD1306 | DC | 22 | GPIO25 |
| SSD1306 | RES | 18 | GPIO24 |
| 按键 | 一端 | 11 | GPIO17 |
| 按键 | 另一端 | 6/9 (GND) | — |
| LED（可选） | 正极经 330Ω | 15 | GPIO22 |
| LED | 负极 | GND | — |

电池回路和 ESP32 版完全一样：

```
电池 + ──► IN+ ─[0.1Ω]─ IN− ──► 电阻箱 ──► 电池 −
电池 + ──► VBS（推荐飞线；留在 IN− 侧则 config.BUS_SENSE = "after_shunt"）
```

**共地**：INA226 的 GND、电池 −、树莓派 GND 必须连在一起。树莓派用独立的
5V 电源（充电器）供电，电池正极绝不接树莓派任何引脚。

## 安装

```bash
sudo raspi-config          # Interface Options -> SPI / I2C 都打开
sudo apt install -y python3-pip i2c-tools fonts-noto-cjk python3-pil
pip3 install smbus2 spidev
```

确认设备：

```bash
ls /dev/i2c-1 /dev/spidev0.0
i2cdetect -y 1             # 看到 INA226 的地址后, 与 config.INA_ADDR 保持一致
```

## 运行

```bash
cd ~/battery-ir-meter/Pi_ZeroW
python3 app.py             # 按键开始
python3 app.py --auto      # 上电直接开始一轮
python3 app.py --sim       # 没有 INA226 时用模拟数据
python3 app.py --no-display
```

单按键：

- 待机页短按：开始
- 采集页短按：提前完成；长按 1 秒：撤销上一个点
- 完成页短按：重测；长按：切换散点图

自动记录：连续 2 秒内电压波动 < 3mV、电流波动 < 1.5mA 记一个点；记录后
读数变化超过 20mV / 0.8mA 才重新等稳定。记录时 LED（如果接了）闪两下，
采满 20 点长亮 0.8 秒。每记录一点就写盘，中途断电不丢已记录的点。

## 数据回电脑

树莓派只写文件，不做拟合：

```bash
# 电脑上（主机名/用户名按自己的改）
scp pi@raspberrypi.local:~/eletronic_test/data/run1.json .
python compute/main.py run1.json        # main.py 支持传文件路径
```

文件格式和仓库 `data/run9.json` 一致（`runs[0].data` 里是 `U0/I0…`）。
数据目录可以用环境变量 `PI_DATA_DIR` 覆盖（默认 `~/eletronic_test/data`）。

## 文件

| 文件 | 说明 |
|---|---|
| `config.py` | 引脚、阈值、数据目录、字体路径 |
| `ina226.py` | INA226 驱动（smbus） |
| `ssd1306_spi.py` | SSD1306 SPI 驱动（spidev + Pillow） |
| `ui.py` | 界面绘制（中文用系统 CJK 字体） |
| `app.py` | 主循环：自动记录、按键、存 JSON |
| `monitor.py` | 只做实时监测，输出 CSV（`t_s,U_V,I_mA`），排查接线用 |

## 说明

- 这套代码只在树莓派上跑；PC 上 `py_compile` 能过语法，但 `RPi.GPIO`、
  `spidev` 在 PC 上不存在。
- 拟合参数、去极值、残差清洗仍然由 `compute/main.py` 负责，Pi 不参与。
- Zero W 单核 1 GHz，显示刷新和 I2C 采样同时跑会变慢；实验期间不要叠加别的
  重负载任务。
