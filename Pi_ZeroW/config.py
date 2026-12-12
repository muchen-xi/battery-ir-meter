# -*- coding: utf-8 -*-
"""树莓派 Zero W 版电池内阻实验 —— 接线与参数。

所有 GPIO 用 BCM 编号。物理引脚见 README。
"""
import os

# ---------- INA226 (I2C1) ----------
I2C_BUS = 1
INA_ADDR = 0x40           # 以 i2cdetect -y 1 扫到的地址为准（不少模块出厂是 0x44）
SHUNT_OHMS = 0.1          # 模块板载 R100
BUS_SENSE = "after_shunt"  # VBS 留在 IN- 侧; 飞线到电池+ 时改 "battery"

# ---------- 标定 (2026-11-28, 万用表为基准) ----------
U_GAIN = 1.0016           # 电池组 12.32V(表) / 12.2996V(芯片修正后)
I_GAIN = 1.0000           # 电流未标定 (串万用表后再填)

# ---------- SSD1306 128x64 (SPI0 + CE0) ----------
SPI_BUS = 0
SPI_DEV = 0
SPI_HZ = 8000000
OLED_DC = 25              # 物理 pin 22
OLED_RES = 24             # 物理 pin 18
OLED_CS = None            # 用 spidev0.0 的 CE0 (物理 pin 24), 不再手动控制
OLED_FLIP = False         # 画面上下颠倒时改 True (默认与 ESP32 版方向一致)

# ---------- 按键 / 提示 ----------
BTN = 17                  # 物理 pin 11, 另一端接 GND, 内部上拉
BTN_LONG_MS = 1000
LED = 22                  # 物理 pin 15, 可选; None = 不用

# ---------- 自动记录 ----------
STABLE_MS = 2000          # 连续稳定多久自动记录 (2s 窗口减少电池漂移影响)
STABLE_U = 0.003          # 窗口内电压波动 < 3 mV
STABLE_I = 0.0015         # 窗口内电流波动 < 1.5 mA
REARM_U = 0.020           # 记录后电压变化 > 20 mV 才重新武装
REARM_I = 0.0008          # 记录后电流变化 > 0.8 mA 即重新武装, 稳定 2 秒自动记录

POINTS = 20
REC_SAMPLES = 8           # 记录时瞬时采样次数
REC_GAP_S = 0.04

# ---------- 输出 ----------
DATA_DIR = os.path.expanduser(
    os.environ.get("PI_DATA_DIR", "~/eletronic_test/data"))
SAMPLES_PER_SEC = 10      # 100 ms 一次 (2s 窗口仍攒 20 个样本)

# 中文字体: 优先 Noto CJK, 其次是文泉驿; 也可以把任意 CJK ttf 放到 ~/fonts/ 下
FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    os.path.expanduser("~/fonts/GenJyuuGothic-P-Regular.ttf"),
)
