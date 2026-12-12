"""串口探测: 判断板上是否跑着 MicroPython。

用法: py -3.9 serial_probe.py COM5 [baud ...]
默认试 115200 和 9600。打开时先放开 DTR/RTS, 避免把板子按进复位/下载模式。
"""
import sys
import time

import serial


def probe(port, baud):
    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = 0.2
    ser.dtr = False
    ser.rts = False
    ser.open()
    try:
        time.sleep(1.5)                 # 等板子启动/打印 banner
        boot = ser.read(8192)
        ser.write(b"\r\n")
        time.sleep(0.3)
        ser.write(b"\x03\x03\r\n")      # Ctrl-C 打断用户程序, 回 REPL
        time.sleep(0.8)
        repl = ser.read(8192)
        return boot, repl
    finally:
        ser.close()


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "COM5"
    bauds = [int(b) for b in sys.argv[2:]] or [115200, 9600]
    for baud in bauds:
        try:
            boot, repl = probe(port, baud)
        except Exception as e:
            print("[%d] 打不开: %r" % (baud, e))
            continue
        print("[%d] 启动输出: %r" % (baud, boot))
        print("[%d] Ctrl-C 后: %r" % (baud, repl))


if __name__ == "__main__":
    main()
