# -*- coding: utf-8 -*-
"""SSD1306 128x64 SPI 驱动 (树莓派, spidev + RPi.GPIO + Pillow)。

只实现这套实验用得到的部分: 清屏、文字、线、矩形、整帧刷新。
"""
import time

import RPi.GPIO as GPIO
import spidev
from PIL import Image, ImageDraw

WIDTH = 128
HEIGHT = 64

# 初始化命令 (与 ESP32 版一致)
_INIT = (
    0xAE,             # display off
    0x20, 0x00,       # horizontal addressing
    0x40,             # start line 0
    0xA1,             # segment remap
    0xA8, 0x3F,       # multiplex 1/64
    0xC8,             # COM scan direction
    0xD3, 0x00,       # display offset
    0xD5, 0x80,       # clock divide
    0xD9, 0xF1,       # pre-charge
    0xDA, 0x12,       # COM pins
    0xDB, 0x30,       # VCOMH
    0x81, 0xCF,       # contrast
    0xA4,             # output follows RAM
    0xA6,             # normal (not inverted)
    0xAD, 0x30,       # internal IREF
    0x8D, 0x14,       # charge pump on
    0xAF,             # display on
)


class SSD1306_SPI:
    def __init__(self, dc, res, cs=None, bus=0, dev=0, speed=8000000,
                 flip=False):
        self.dc = dc
        self.res = res
        self.cs = cs
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(dc, GPIO.OUT)
        GPIO.setup(res, GPIO.OUT)
        if cs is not None:
            GPIO.setup(cs, GPIO.OUT)
            GPIO.output(cs, 1)

        self.spi = spidev.SpiDev()
        self.spi.open(bus, dev)
        self.spi.max_speed_hz = speed
        self.spi.mode = 0

        GPIO.output(res, 0)
        time.sleep(0.01)
        GPIO.output(res, 1)
        time.sleep(0.01)

        self.img = Image.new("1", (WIDTH, HEIGHT), 0)
        self.draw = ImageDraw.Draw(self.img)
        self._cmd(*_INIT)
        if flip:
            self._cmd(0xA0, 0xC0)     # 180°
        self.show()

    # ---------- 底层 ----------
    def _cmd(self, *cmds):
        if self.cs is not None:
            GPIO.output(self.cs, 0)
        GPIO.output(self.dc, 0)
        self.spi.writebytes(list(cmds))
        if self.cs is not None:
            GPIO.output(self.cs, 1)

    def _data(self, buf):
        if self.cs is not None:
            GPIO.output(self.cs, 0)
        GPIO.output(self.dc, 1)
        try:
            self.spi.writebytes2(buf)
        except AttributeError:
            self.spi.writebytes(list(buf))
        if self.cs is not None:
            GPIO.output(self.cs, 1)

    def _pack(self):
        """PIL 1-bit 图像 -> SSD1306 页格式 (每页 128 字节, bit0 在上)。"""
        px = self.img.load()
        buf = bytearray(WIDTH * HEIGHT // 8)
        for page in range(HEIGHT // 8):
            base = page * WIDTH
            y0 = page * 8
            for x in range(WIDTH):
                b = 0
                for bit in range(8):
                    if px[x, y0 + bit]:
                        b |= 1 << bit
                buf[base + x] = b
        return buf

    def show(self):
        self._cmd(0x21, 0, WIDTH - 1, 0x22, 0, HEIGHT // 8 - 1)
        self._data(self._pack())

    # ---------- 绘图 ----------
    def clear(self):
        self.draw.rectangle((0, 0, WIDTH - 1, HEIGHT - 1), fill=0)

    def text(self, s, x, y, font):
        self.draw.text((x, y), s, font=font, fill=1)

    def line(self, x1, y1, x2, y2):
        self.draw.line((x1, y1, x2, y2), fill=1)

    def rect(self, x, y, w, h):
        self.draw.rectangle((x, y, x + w - 1, y + h - 1), outline=1)

    def fill_rect(self, x, y, w, h):
        self.draw.rectangle((x, y, x + w - 1, y + h - 1), fill=1)

    def close(self):
        self.spi.close()
        GPIO.cleanup()
