# -*- coding: utf-8 -*-
"""排针 21/22 回环测试。

用法:
  1. 拔掉 INA226 的 SDA/SCL
  2. 用一根杜邦线短接排针 21 和 22
  3. mpremote run tools/i2c_loopback.py
  4. 测完拔掉短接线, 软复位恢复 I2C

驱动 21 为低时 22 应读到 0; 释放为高时 22 应读到 1。
两项都对 = 排针 21/22 与 ESP32 连通; 否则排针那段可能断线。
"""
import time

from machine import Pin


def main():
    out = Pin(21, Pin.OPEN_DRAIN, Pin.PULL_UP)
    inp = Pin(22, Pin.IN, Pin.PULL_UP)
    time.sleep_ms(50)

    out.value(0)
    time.sleep_ms(30)
    low = inp.value()

    out.value(1)
    time.sleep_ms(30)
    high = inp.value()

    print("21 拉低 -> 22 读到", low, "(应为 0)")
    print("21 释放 -> 22 读到", high, "(应为 1)")
    if low == 0 and high == 1:
        print("回环 OK: 排针 21/22 与 ESP32 连通")
    else:
        print("回环失败: 检查短接线 / 排针是否断线")


main()
