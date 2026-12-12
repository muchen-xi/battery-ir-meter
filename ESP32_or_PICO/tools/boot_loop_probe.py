"""复位后连续抓 10 秒串口, 统计启动次数, 判断是否在重启循环。

用法: py -3.9 boot_loop_probe.py COM5 [baud]
"""
import sys
import time

import serial


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "COM5"
    baud = int(sys.argv[2]) if len(sys.argv) > 2 else 115200

    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = 0.1
    ser.open()
    try:
        ser.dtr = False
        ser.rts = True
        time.sleep(0.15)
        ser.rts = False
        ser.reset_input_buffer()
        chunks = []
        t0 = time.time()
        while time.time() - t0 < 10:
            b = ser.read(4096)
            if b:
                chunks.append(b)
        data = b"".join(chunks)
    finally:
        ser.close()

    print("共 %d bytes, %d 次 'ets Jun' 启动标志"
          % (len(data), data.count(b"ets Jun")))
    print(data.decode("utf-8", "replace")[-3000:])


if __name__ == "__main__":
    main()
