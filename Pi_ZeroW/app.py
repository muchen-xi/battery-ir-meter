# -*- coding: utf-8 -*-
"""电池内阻实验 —— 树莓派 Zero W 主程序。

只负责采样、显示、存文件; 拟合不在 Pi 上做, 数据回电脑交给 compute/。
用法:
    python3 app.py            # 正常跑, 按键开始
    python3 app.py --auto     # 上电直接开始一轮
    python3 app.py --sim      # 没有 INA226 时用模拟数据
    python3 app.py --no-display
"""
import argparse
import datetime
import json
import os
import random
import time

import config

try:
    from smbus2 import SMBus
except ImportError:
    from smbus import SMBus

import ina226
from ssd1306_spi import SSD1306_SPI
from ui import UI


# ===================== 模拟数据源 =====================
class FakeINA226:
    E0 = 12.0
    R0 = 0.0362
    SCHEDULE = (0.0, 0.10, 0.14, 0.18, 0.23, 0.28, 0.33, 0.38, 0.43, 0.47,
                0.51, 0.55, 0.59, 0.63, 0.67, 0.70, 0.73, 0.76, 0.78, 0.80, 0.81)

    def __init__(self):
        self.k = 0
        self.e = self.E0

    def present(self):
        return False

    def set_load(self, k):
        self.k = k if k < len(self.SCHEDULE) else len(self.SCHEDULE) - 1

    def read(self):
        i = self.SCHEDULE[self.k] + random.uniform(-0.0008, 0.0008)
        i = max(i, 0.0)
        self.e += random.uniform(-0.00003, 0.00003)
        self.e = min(max(self.e, self.E0 - 0.0005), self.E0 + 0.0005)
        u = self.e - i * self.R0 + random.uniform(-0.0006, 0.0006)
        return u, i


# ===================== 按键 / LED =====================
class Button:
    def __init__(self, pin, long_ms=1000):
        import RPi.GPIO as GPIO
        self.GPIO = GPIO
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
        self.pin = pin
        self.long_ms = long_ms
        self.prev = 1
        self.down_at = 0.0
        self.long_fired = False

    def poll(self):
        v = self.GPIO.input(self.pin)
        now = time.monotonic()
        event = None
        if v == 0 and self.prev == 1:
            self.down_at = now
            self.long_fired = False
        elif v == 0 and self.prev == 0:
            if (not self.long_fired and
                    (now - self.down_at) * 1000 >= self.long_ms):
                self.long_fired = True
                event = "long"
        elif v == 1 and self.prev == 0:
            if not self.long_fired:
                event = "short"
        self.prev = v
        return event


class Led:
    def __init__(self, pin):
        import RPi.GPIO as GPIO
        self.GPIO = GPIO
        self.pin = pin
        if pin is not None:
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(pin, GPIO.OUT)
            GPIO.output(pin, 0)

    def blink(self, times, on_s, off_s):
        if self.pin is None:
            return
        for _ in range(times):
            self.GPIO.output(self.pin, 1)
            time.sleep(on_s)
            self.GPIO.output(self.pin, 0)
            time.sleep(off_s)

    def hold(self, seconds):
        if self.pin is None:
            return
        self.GPIO.output(self.pin, 1)
        time.sleep(seconds)
        self.GPIO.output(self.pin, 0)


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def trimmed(vals):
    v = sorted(vals)
    if len(v) >= 4:
        v = v[1:-1]
    return sum(v) / len(v)


def setup_sensor(sim):
    if sim:
        return FakeINA226(), True, None
    bus = SMBus(config.I2C_BUS)
    dev = ina226.INA226(bus, addr=config.INA_ADDR,
                        shunt_ohms=config.SHUNT_OHMS,
                        u_gain=config.U_GAIN, i_gain=config.I_GAIN)
    if not dev.present():
        raise SystemExit("INA226 未找到 (addr 0x%02X); 用 --sim 可跑模拟"
                         % config.INA_ADDR)
    return dev, False, bus


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true", help="用模拟数据")
    ap.add_argument("--no-display", action="store_true")
    ap.add_argument("--auto", action="store_true", help="上电直接开始一轮")
    args = ap.parse_args()

    sensor, sim, bus = setup_sensor(args.sim)

    disp = ui = None
    if not args.no_display:
        try:
            disp = SSD1306_SPI(config.OLED_DC, config.OLED_RES, config.OLED_CS,
                               config.SPI_BUS, config.SPI_DEV, config.SPI_HZ,
                               config.OLED_FLIP)
            ui = UI(disp)
        except Exception as e:
            print("display disabled:", e)

    btn = Button(config.BTN, config.BTN_LONG_MS)
    led = Led(config.LED)

    state = "idle"
    pts = []
    next_n = 0
    saved_name = None
    page = 0
    started_at = None
    armed = True
    win = []
    u_disp = 0.0
    i_disp = 0.0
    live_quiet = False   # 记录一点后暂停滚屏, 读数变化后恢复
    uh = []
    ih = []
    rec_u = 0.0
    rec_i = 0.0

    def emit(ev, **kw):
        # 终端/ PiManager 里人眼可读的输出 (录视频用)
        if ev == "boot":
            print("INA226 已就绪  addr=0x%02X  shunt=%sΩ  目标=%d点"
                  % (kw.get("addr", 0), kw.get("shunt_ohms"),
                     kw.get("target", 0)), flush=True)
        elif ev == "run":
            print("开始采集: 拧动变阻器, 读数稳定 %.0f 秒自动记录"
                  % (config.STABLE_MS / 1000.0), flush=True)
        elif ev == "live":
            print("U = %9.5f V    I = %+9.3f mA"
                  % (kw["U"], kw["I"] * 1000), flush=True)
        elif ev == "pt":
            print(">>> 第 %d 点已记录   U=%.5f V   I=%+.3f mA"
                  % (kw["n"] + 1, kw["U"], kw["I"] * 1000), flush=True)
        elif ev == "done":
            print("成功保存", flush=True)
            print("文件: %s" % kw.get("file", ""), flush=True)
        elif ev == "undo":
            print("已撤销第 %d 点" % (kw["n"] + 1), flush=True)
        elif ev == "error":
            print("错误: %s" % kw.get("msg", ev), flush=True)
        else:
            print(ev, flush=True)

    def read_sensor():
        try:
            u, i = sensor.read()
        except OSError:
            return None
        if config.BUS_SENSE == "after_shunt" and not sim:
            u += i * config.SHUNT_OHMS
        return u, i

    def capture_point():
        us = []
        iv = []
        for _ in range(config.REC_SAMPLES):
            r = read_sensor()
            if r is None:
                return None
            us.append(r[0])
            iv.append(r[1])
            time.sleep(config.REC_GAP_S)
        return trimmed(us), trimmed(iv)

    def next_name():
        os.makedirs(config.DATA_DIR, exist_ok=True)
        k = 1
        while True:
            name = "run%d.json" % k
            if not os.path.exists(os.path.join(config.DATA_DIR, name)):
                break
            k += 1
        return name

    def save_run():
        """每记录一点就写盘, 随时可查已记录点数"""
        data = {}
        for p in pts:
            data["U%d" % p["n"]] = p["U"]
            data["I%d" % p["n"]] = p["I"]
        obj = {
            "captured_at": now_str(),
            "port": "pi",
            "device": {
                "sim": sim,
                "shunt_ohms": config.SHUNT_OHMS,
                "addr": config.INA_ADDR,
                "target": config.POINTS,
                "samples": config.REC_SAMPLES,
            },
            "runs": [{
                "started_at": started_at or now_str(),
                "data": data,
                "n": len(pts),
                "file": saved_name,
            }],
        }
        os.makedirs(config.DATA_DIR, exist_ok=True)
        with open(os.path.join(config.DATA_DIR, saved_name), "w",
                  encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)

    def begin_run():
        nonlocal state, pts, next_n, saved_name, page, armed, started_at, live_quiet
        pts = []
        del uh[:]
        del ih[:]
        del win[:]
        armed = True
        live_quiet = False
        next_n = 0
        saved_name = next_name()
        page = 0
        started_at = now_str()
        if sim:
            sensor.set_load(0)
        emit("run", sim=sim)
        state = "rec"

    def finish_run():
        nonlocal state, page
        if not pts:
            state = "idle"
            return
        save_run()
        page = 0
        emit("done", n=len(pts), file=saved_name)
        state = "done"
        led.hold(0.8)

    def undo_point():
        nonlocal next_n, rec_u, rec_i
        if not pts:
            return
        p = pts.pop()
        next_n = p["n"]
        if pts:
            rec_u, rec_i = pts[-1]["U"], pts[-1]["I"]
            save_run()
        else:
            try:
                os.remove(os.path.join(config.DATA_DIR, saved_name))
            except OSError:
                pass
        emit("undo", n=p["n"])
        led.blink(1, 0.3, 0)
        if ui:
            ui.undone(p["n"])
        time.sleep(0.6)

    def record_point():
        nonlocal state, next_n, rec_u, rec_i
        r = capture_point()
        if r is None:
            emit("error", where="read", msg="INA226 lost")
            state = "idle"
            return
        u, i = r
        n = next_n
        pts.append({"n": n, "U": round(u, 5), "I": round(i, 6)})
        emit("pt", n=n, U=round(u, 5), I=round(i, 6))
        save_run()
        next_n = n + 1
        rec_u, rec_i = u, i
        if sim and next_n < len(sensor.SCHEDULE):
            sensor.set_load(next_n)
        led.blink(2, 0.08, 0.08)
        if ui:
            ui.recorded(n, u, i)
        time.sleep(0.7)
        if next_n >= config.POINTS:
            finish_run()

    def stable():
        if len(win) < config.STABLE_MS * config.SAMPLES_PER_SEC // 1000:
            return False
        us = [p[0] for p in win]
        iv = [p[1] for p in win]
        return (max(us) - min(us) < config.STABLE_U and
                max(iv) - min(iv) < config.STABLE_I)

    def changed():
        return (abs(u_disp - rec_u) > config.REARM_U or
                abs(i_disp - rec_i) > config.REARM_I)

    emit("boot", sim=sim, shunt_ohms=config.SHUNT_OHMS,
         addr=config.INA_ADDR, target=config.POINTS,
         samples=config.REC_SAMPLES)
    if args.auto:
        begin_run()

    last_sensor = last_draw = last_live = 0.0
    try:
        while True:
            now = time.monotonic()

            if (state in ("idle", "rec")
                    and now - last_sensor >= 1.0 / config.SAMPLES_PER_SEC):
                r = read_sensor()
                if r is not None:
                    uh.append(r[0])
                    ih.append(r[1])
                    if len(uh) > 8:
                        uh.pop(0)
                        ih.pop(0)
                    u_disp = sum(uh) / len(uh)
                    i_disp = sum(ih) / len(ih)
                    if state == "rec":
                        win.append((u_disp, i_disp))
                        if len(win) > config.STABLE_MS * config.SAMPLES_PER_SEC // 1000:
                            win.pop(0)
                last_sensor = now

            if (state in ("idle", "rec") and not live_quiet
                    and now - last_live >= 0.5):
                emit("live", U=round(u_disp, 5), I=round(i_disp, 6))
                last_live = now

            if state == "idle":
                if now - last_draw >= 0.2:
                    if ui:
                        ui.idle(u_disp, i_disp, sim)
                    last_draw = now
                if btn.poll() == "short":
                    begin_run()
                    last_draw = 0
                    last_live = 0

            elif state == "rec":
                if now - last_draw >= 0.2:
                    if ui:
                        ui.rec(next_n,
                               "等待稳定" if armed else "请拧变阻",
                               u_disp, i_disp, sim)
                    last_draw = now
                ev = btn.poll()
                if ev == "short":
                    finish_run()
                    last_draw = 0
                    continue
                elif ev == "long":
                    undo_point()
                    armed = True
                    del win[:]
                    live_quiet = False
                    last_draw = 0
                    continue
                if armed:
                    if stable():
                        armed = False
                        record_point()
                        del win[:]
                        live_quiet = True
                        last_draw = 0
                elif changed():
                    armed = True
                    del win[:]
                    live_quiet = False
                    last_draw = 0

            elif state == "done":
                if now - last_draw >= 0.3:
                    if ui:
                        if page == 0:
                            ui.done(len(pts), saved_name)
                        else:
                            ui.graph(pts)
                    last_draw = now
                ev = btn.poll()
                if ev == "short":
                    begin_run()
                    last_draw = 0
                    last_live = 0
                elif ev == "long":
                    page = 1 - page
                    last_draw = 0

            time.sleep(0.01)
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        if disp:
            disp.close()
        if bus is not None:
            bus.close()


if __name__ == "__main__":
    main()
