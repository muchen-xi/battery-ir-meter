# -*- coding: utf-8 -*-
"""INA226 电压/电流/功率监测驱动 (MicroPython, I2C)。

量纲换算(芯片固定):
    VBUS   1 LSB = 1.25 mV, 量程 0~40.96 V(引脚耐压 36 V)
    VSHUNT 1 LSB = 2.5 µV,  有符号, 满量程 ±81.92 mV

满量程配置下:
    最大电流 = 81.92mV / R_shunt        (R=0.1Ω → ±819.2mA)
    电流分辨率 = 最大电流 / 32768        (R=0.1Ω → 25µA)
    校准寄存器 CAL = 0.00512 / (I_LSB × R_shunt) = 2048 (任意分流电阻都一样)
    功率 1 LSB = 25 × I_LSB

配置寄存器位:
    [15]   复位     [11:9] AVG 平均次数  [8:6] VBUS 转换时间
    [5:3]  VSHUNT 转换时间             [2:0] 模式(0b111 = 分流+总线连续)
"""

import time

# 寄存器地址
CONFIG = 0x00
SHUNT_VOLTAGE = 0x01
BUS_VOLTAGE = 0x02
POWER = 0x03
CURRENT = 0x04
CALIBRATION = 0x05
MASK_ENABLE = 0x06
ALERT = 0x07
MANUFACTURER_ID = 0xFE     # 0x5449 ("TI")
DIE_ID = 0xFF              # 0x2260

# 平均次数/转换时间 -> 寄存器编码
_AVG_CODES = {1: 0, 4: 1, 16: 2, 64: 3, 128: 4, 256: 5, 512: 6, 1024: 7}
_CT_CODES = {140: 0, 204: 1, 332: 2, 588: 3, 1100: 4, 2116: 5, 4156: 6, 8244: 7}


class INA226:
    """总线在分流电阻之后读完电压时, 把 VBUS 单独接到电池正极即可测端电压。

    R100 = 0.1Ω 时满量程 ±819.2mA, 电流分辨率 25µA, CAL=2048。
    """

    def __init__(self, i2c, addr=0x40, shunt_ohms=0.1, max_current=None,
                 avg=16, conv_us=1100, mode=0x07, configure=True):
        self.i2c = i2c
        self.addr = addr
        self.shunt_ohms = shunt_ohms
        if max_current is None:
            max_current = 0.08192 / shunt_ohms
        self.max_current = max_current
        self.current_lsb = max_current / 32768.0
        self.cal = int(0.00512 / (self.current_lsb * shunt_ohms))
        if self.cal < 1 or self.cal > 0xFFFF:
            raise ValueError("CAL 超出 16 位: 检查分流电阻与量程")
        self.avg = avg
        self.conv_us = conv_us
        self.mode = mode
        if configure:
            self.configure()

    # ---------- 底层 ----------
    def _write(self, reg, value):
        """写 16 位寄存器, 大端(高字节在前)。"""
        self.i2c.writeto_mem(self.addr, reg,
                             bytes([(value >> 8) & 0xFF, value & 0xFF]))

    def _read(self, reg, signed=False):
        """读 16 位寄存器; signed=True 时按补码解释(分流/电流/告警是带符号的)。"""
        b = self.i2c.readfrom_mem(self.addr, reg, 2)
        v = (b[0] << 8) | b[1]
        if signed and v & 0x8000:
            v -= 0x10000
        return v

    # ---------- 配置 ----------
    def configure(self):
        """写配置寄存器 + 校准寄存器。

        配置 = AVG 编码 << 9 | 转换时间 << 6 | 转换时间 << 3 | 连续模式
        校准值决定电流/功率寄存器的换算比例, 见文件头公式。
        """
        cfg = ((_AVG_CODES[self.avg] << 9) | (_CT_CODES[self.conv_us] << 6) |
               (_CT_CODES[self.conv_us] << 3) | (self.mode & 0x07))
        self._write(CONFIG, cfg)
        self._write(CALIBRATION, self.cal)

    def reset(self):
        """软复位后重新配置(复位会清掉 CAL)。"""
        self._write(CONFIG, 0x8000)
        time.sleep_ms(10)
        self.configure()

    def present(self):
        """读厂商 ID 和 Die ID 判断芯片是否在线。"""
        try:
            return (self._read(MANUFACTURER_ID) == 0x5449 and
                    self._read(DIE_ID) == 0x2260)
        except OSError:
            return False

    # ---------- 读数 ----------
    def bus_voltage(self):
        """VBUS, 单位 V (LSB 1.25mV, 量程 0~36V)。"""
        return self._read(BUS_VOLTAGE) * 1.25e-3

    def shunt_voltage(self):
        """分流电压, 单位 V (LSB 2.5µV, 带符号)。"""
        return self._read(SHUNT_VOLTAGE, True) * 2.5e-6

    def current(self):
        """电流, 单位 A (带符号, 分辨率 = current_lsb)。"""
        return self._read(CURRENT, True) * self.current_lsb

    def power(self):
        """功率, 单位 W (LSB = 25 × current_lsb)。"""
        return self._read(POWER) * 25 * self.current_lsb

    def read(self):
        """一次取回 (端电压 V, 电流 A)。"""
        return self.bus_voltage(), self.current()

    def update_period_ms(self):
        """一次完整更新(分流+总线)的理论时长, 用于安排采样间隔。"""
        return 1e-3 * self.avg * 2 * self.conv_us
