# -*- coding: utf-8 -*-
"""I2C 双重验证: 硬件 I2C 读寄存器 + 软件模拟 I2C 查 ACK。

用法: mpremote run tools/i2c_probe.py
0x75 是板载 IP5306(对照组, 必定应答), 0x40 是 INA226。
软件 I2C 里 ack=0 表示从机拉低了 SDA, 即有应答。
"""
import time

from machine import I2C, Pin


def hw_read():
    i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=100000)
    print("hw scan:", [hex(a) for a in i2c.scan()])
    for addr in (0x75, 0x40):
        try:
            b = i2c.readfrom_mem(addr, 0x00, 1)
            print("hw read", hex(addr), "reg0 =", hex(b[0]))
        except Exception as e:
            print("hw read", hex(addr), "fail:", repr(e))


def bb_ack(addr):
    """软件模拟 I2C, 只发地址字节, 读 ACK 位。"""
    sda = Pin(21, Pin.OPEN_DRAIN, Pin.PULL_UP)
    scl = Pin(22, Pin.OPEN_DRAIN, Pin.PULL_UP)
    sda.value(1)
    scl.value(1)
    time.sleep_us(20)
    sda.value(0)                 # START
    time.sleep_us(20)
    scl.value(0)
    byte = (addr << 1) & 0xFE    # 写方向
    for i in range(7, -1, -1):
        sda.value((byte >> i) & 1)
        time.sleep_us(20)
        scl.value(1)
        time.sleep_us(20)
        scl.value(0)
        time.sleep_us(20)
    sda.value(1)                 # 释放 SDA 等 ACK
    time.sleep_us(20)
    scl.value(1)
    time.sleep_us(20)
    ack = sda.value()            # 0 = ACK
    scl.value(0)
    sda.value(0)                 # STOP
    time.sleep_us(20)
    scl.value(1)
    time.sleep_us(20)
    sda.value(1)
    return ack


def main():
    hw_read()
    for addr in (0x75, 0x40):
        print("bitbang", hex(addr), "ack =", bb_ack(addr), "(0=应答)")


main()
