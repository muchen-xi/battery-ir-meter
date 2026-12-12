"""复位并抓 ESP32 串口启动日志。

用法: py -3.9 reset_probe.py COM5 [baud]
默认 74880 —— ESP32 ROM 的 bootloader 日志固定用这个波特率打印,
能判断板子到底有没有在启动、启动到哪一步。
"""
import sys
import time

import serial


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "COM5"
    baud = int(sys.argv[2]) if len(sys.argv) > 2 else 74880

    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = 0.2
    ser.open()
    try:
        # IO0 拉高(正常启动), EN 拉低再拉高 -> 复位
        ser.dtr = False
        ser.rts = True
        time.sleep(0.15)
        ser.rts = False
        time.sleep(0.05)
        ser.reset_input_buffer()
        time.sleep(2.5)
        data = ser.read(16384)
    finally:
        ser.close()

    print("baud=%d, %d bytes" % (baud, len(data)))
    try:
        print(data.decode("utf-8", "replace"))
    except Exception:
        print(repr(data))


if __name__ == "__main__":
    main()
