# -*- coding: utf-8 -*-
"""INA226 驱动 (树莓派, smbus/smbus2)。

和 ESP32 版寄存器逻辑一致:
    VBUS   1 LSB = 1.25 mV
    VSHUNT 1 LSB = 2.5 µV (有符号)
    CAL = 2048 (R=0.1Ω)
"""
import time

CONFIG = 0x00
SHUNT_VOLTAGE = 0x01
BUS_VOLTAGE = 0x02
POWER = 0x03
CURRENT = 0x04
CALIBRATION = 0x05
MASK_ENABLE = 0x06
ALERT = 0x07
MANUFACTURER_ID = 0xFE
DIE_ID = 0xFF

_AVG_CODES = {1: 0, 4: 1, 16: 2, 64: 3, 128: 4, 256: 5, 512: 6, 1024: 7}
_CT_CODES = {140: 0, 204: 1, 332: 2, 588: 3, 1100: 4, 2116: 5, 4156: 6, 8244: 7}


class INA226:
    def __init__(self, bus, addr=0x40, shunt_ohms=0.1, avg=16,
                 conv_us=1100, mode=0x07, u_gain=1.0, i_gain=1.0):
        self.bus = bus
        self.addr = addr
        self.shunt_ohms = shunt_ohms
        self.u_gain = u_gain
        self.i_gain = i_gain
        self.max_current = 0.08192 / shunt_ohms
        self.current_lsb = self.max_current / 32768.0
        self.cal = int(0.00512 / (self.current_lsb * shunt_ohms))
        if self.cal < 1 or self.cal > 0xFFFF:
            raise ValueError("CAL 超出 16 位")
        self.avg = avg
        self.conv_us = conv_us
        self.mode = mode
        self.configure()

    def _write(self, reg, value):
        self.bus.write_i2c_block_data(
            self.addr, reg, [(value >> 8) & 0xFF, value & 0xFF])

    def _read(self, reg, signed=False):
        b = self.bus.read_i2c_block_data(self.addr, reg, 2)
        v = (b[0] << 8) | b[1]
        if signed and v & 0x8000:
            v -= 0x10000
        return v

    def configure(self):
        cfg = ((_AVG_CODES[self.avg] << 9) |
               (_CT_CODES[self.conv_us] << 6) |
               (_CT_CODES[self.conv_us] << 3) |
               (self.mode & 0x07))
        self._write(CONFIG, cfg)
        self._write(CALIBRATION, self.cal)

    def reset(self):
        self._write(CONFIG, 0x8000)
        time.sleep(0.01)
        self.configure()

    def present(self):
        try:
            return (self._read(MANUFACTURER_ID) == 0x5449 and
                    self._read(DIE_ID) == 0x2260)
        except OSError:
            return False

    def bus_voltage(self):
        return self._read(BUS_VOLTAGE) * 1.25e-3 * self.u_gain

    def shunt_voltage(self):
        return self._read(SHUNT_VOLTAGE, True) * 2.5e-6

    def current(self):
        return self._read(CURRENT, True) * self.current_lsb * self.i_gain

    def power(self):
        return self._read(POWER) * 25 * self.current_lsb * self.i_gain

    def read(self):
        return self.bus_voltage(), self.current()
