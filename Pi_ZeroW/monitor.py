# -*- coding: utf-8 -*-
"""INA226 实时监测 (上位机查看用)。

每行一条 CSV: t_s,U_V,I_mA。Ctrl+C 结束。
U 为端电压；config.BUS_SENSE == "after_shunt" 时按 U += I×R 修正
(与 app.py 一致)。接触不良时输出 #ERR 行并继续, 不中断监测。

用法:
    python3 monitor.py             # 5 Hz
    python3 monitor.py --hz 10     # 10 Hz
"""
import argparse
import sys
import time

import smbus2

import config
from ina226 import INA226


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hz", type=float, default=5)
    ap.add_argument("--addr", type=lambda s: int(s, 0), default=config.INA_ADDR)
    args = ap.parse_args()

    bus = smbus2.SMBus(config.I2C_BUS)
    ina = INA226(bus, addr=args.addr, shunt_ohms=config.SHUNT_OHMS,
                 u_gain=config.U_GAIN, i_gain=config.I_GAIN)
    if not ina.present():
        sys.exit(f"INA226 不在 0x{args.addr:02X}")

    period = 1.0 / args.hz
    print("t_s,U_V,I_mA", flush=True)
    t0 = time.monotonic()
    try:
        while True:
            try:
                u, i = ina.read()
                if config.BUS_SENSE == "after_shunt":
                    u += i * config.SHUNT_OHMS
                print(f"{time.monotonic() - t0:.3f},{u:.5f},{i * 1000:+.3f}",
                      flush=True)
            except OSError as e:
                print(f"#ERR,{e}", flush=True)
            time.sleep(period)
    except KeyboardInterrupt:
        pass
    finally:
        bus.close()


if __name__ == "__main__":
    main()
