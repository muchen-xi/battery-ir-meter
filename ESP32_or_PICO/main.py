# -*- coding: utf-8 -*-
# =============================================================================
# 电池内阻测量固件 (伏安法)                     版本: v1.0.1   2026-11-27
# =============================================================================
# 硬件:
#   ESP32 + INA226 (R100, 0.1Ω 分流) + SSD1306 128x64 (SPI) + 三个按键
#
# 板上文件:
#   main.py     本文件
#   ina226.py   INA226 驱动
#   cjkfont.py  GB2312 点阵字库查找
#   cjk16.bin / cjk_cps.bin  字库数据 (运行时读 flash, 不占 RAM)
#   ssd1306.py  OLED 驱动
#
# 流程:
#   1. 待机: 屏幕和串口实时显示 U、I
#   2. 按 START 开始一轮采集
#   3. 拧电阻箱到目标档位, 看读数稳定后按 START 记录一个点, 屏幕回"已记录"
#   4. 采满 20 组自动存 runN.json; 也可以随时按 NEXT 提前完成
#   PREV: 撤销上一个点
#
# 串口输出: 每行一个 JSON (JSONL), 115200 波特率
#   {"ev":"boot","sim":false,"shunt_ohms":0.1,"cal":2048,...}
#   {"ev":"live","U":11.93430,"I":0.101200}       实时读数, 约 2Hz
#   {"ev":"run","sim":false}
#   {"ev":"pt","n":0,"U":11.93430,"I":0.101200}
#   {"ev":"undo","n":0}
#   {"ev":"done","n":20,"file":"run1.json"}
#
# 按键: 4=START/记录  26=PREV/撤销  27=NEXT/提前完成
#       完成页 PREV/NEXT 翻页, START 开始新一轮
#
# 说明:
#   - 数据点编号从 0 起: U0/I0 … U19/I19
#   - 拟合不在板上做, 数据存成 JSON 由电脑端自己算
#   - 没有 INA226 时自动进入模拟模式 (屏幕右上角 SIM, JSON 里 sim=true)
# =============================================================================

import time
import machine
import framebuf

import ssd1306
import cjkfont
import ina226

try:
    import ujson as json
except ImportError:
    import json


# ===================== 接线配置 =====================
# 改接线只改这一段, 其余代码不引用具体引脚号
I2C_ID = 0
I2C_SCL = 22
I2C_SDA = 21
I2C_FREQ = 400000

INA_ADDR = 0x40
SHUNT_OHMS = 0.1          # R100 = 0.1Ω;  换 R010 时改 0.01, 满量程自动变 8.192A
# VBUS 接法:
#   "after_shunt" — 多数模块出厂时 VBUS 在分流电阻之后, 读到的不是电池端电压,
#                   固件自动修正 U = Vbus + I*Rshunt (电流从电池正极流出时为正)
#   "battery"     — VBUS 单独飞线到电池正极(推荐), 直接读端电压, 不修正
BUS_SENSE = "after_shunt"

# OLED: 硬件 SPI2, T-Call 版接线 (避开 SIM800 的 4/5/23/26/27/32/33)
OLED_SCK = 18
OLED_MOSI = 19
OLED_MISO = 39           # 不使用; 仅输入脚当 MISO 占位
OLED_CS = 14
OLED_DC = 25             # 13 让给蓝灯
OLED_RES = 2
OLED_FLIP = True         # 屏幕物理装反 180°, 初始化后 rotate(1) 翻回来

# 单按键: 一端接 GPIO15, 另一端接 GND, 内部上拉, 按下读 0
BTN = 15
BTN_LONG_MS = 1000

# 提示: 没有蜂鸣器时用板载蓝灯
LED_PIN = 13

# 上电直接开始一轮(没有按键时测试用; 默认 False, 上电待机等按键)
AUTO_START = False

# ===================== 测量参数 =====================
POINTS = 20               # 一轮采集点数, 采满自动结束
REC_SAMPLES = 8           # 每次确认时瞬时读数次数(去极值平均后作为一个点)
REC_GAP_MS = 40           # 读数间隔, 略大于 INA226 一次更新(AVG=16, 1.1ms → 约 35ms)
INA_AVG = 16              # INA226 硬件平均次数
INA_CONV_US = 1100        # 分流/总线单次转换时间(µs)

# ===================== 自动记录参数 =====================
STABLE_MS = 4000          # 连续稳定多久自动记录一个点
STABLE_N = STABLE_MS // 200
STABLE_U = 0.003          # 窗口内电压波动 < 3 mV
STABLE_I = 0.0015         # 窗口内电流波动 < 1.5 mA
REARM_U = 0.020           # 记录后电压变化 > 20 mV 才重新武装
REARM_I = 0.005           # 记录后电流变化 > 5 mA 才重新武装


# ===================== 运行状态 =====================
# 状态机: idle(待机) -> rec(采集) -> done(完成) -> idle/rec
# pts 里每个元素: {"n": 点编号, "U": 端电压 V, "I": 电流 A}
oled = None
sensor = None
SIM = False               # True = INA226 不在, 用模拟数据源
led = None

btn = None                # 单按键
armed = True              # 采集中: True = 正在等读数稳定
_win = []                 # 稳定判定窗口 [(U, I), ...]
rec_u = 0.0               # 上一个记录点的读数, 用于判断"变过了"
rec_i = 0.0

state = "idle"
pts = []
next_n = 0                # 下一个要记录的点编号, 从 0 起(撤销后回退到被撤销的编号)
page = 0                  # 完成页: 0=数值/文件名, 1=U-I 散点图
saved_name = None
u_disp = 0.0              # 界面最近一次读数(缓存, 避免每次重绘都读 I2C)
i_disp = 0.0

# 显示平滑: 只影响屏幕, 记录仍用原始采样(capture_point 的去极值平均)
DISP_N = 8
_u_hist = []
_i_hist = []

_screen = None            # 当前界面名, 用于判断是否需要整屏重画
_idle_key = None
_rec_key = None


def _switch(name):
    """切换到某个界面; 返回 True 表示需要整屏重画。"""
    global _screen, _idle_key, _rec_key
    if _screen != name:
        _screen = name
        _idle_key = None
        _rec_key = None
        return True
    return False


# ===================== 传感器 =====================
class FakeINA226:
    """INA226 未到货时的占位数据源, 输出结构与真驱动一致。"""

    E0 = 12.0
    R0 = 0.0362
    SCHEDULE = (0.0, 0.10, 0.14, 0.18, 0.23, 0.28, 0.33, 0.38, 0.43, 0.47,
                0.51, 0.55, 0.59, 0.63, 0.67, 0.70, 0.73, 0.76, 0.78, 0.80, 0.81)

    def __init__(self):
        self.k = 0
        self.cal = 0
        self.e = self.E0

    def present(self):
        return False

    def reset(self):
        pass

    def set_load(self, k):
        self.k = k if k < len(self.SCHEDULE) else len(self.SCHEDULE) - 1

    def read(self):
        import random
        i = self.SCHEDULE[self.k] + random.uniform(-0.0008, 0.0008)
        if i < 0.0:
            i = 0.0
        # 电动势缓慢随机漂移 ±0.5mV, 不与电流序列相关, 避免人为偏置斜率
        self.e += random.uniform(-0.00003, 0.00003)
        if self.e > self.E0 + 0.0005:
            self.e = self.E0 + 0.0005
        elif self.e < self.E0 - 0.0005:
            self.e = self.E0 - 0.0005
        u = self.e - i * self.R0 + random.uniform(-0.0006, 0.0006)
        return u, i


def setup_sensor():
    global sensor, SIM
    try:
        i2c = machine.I2C(I2C_ID, scl=machine.Pin(I2C_SCL),
                          sda=machine.Pin(I2C_SDA), freq=I2C_FREQ)
        dev = ina226.INA226(i2c, addr=INA_ADDR, shunt_ohms=SHUNT_OHMS,
                            avg=INA_AVG, conv_us=INA_CONV_US)
        if dev.present():
            sensor = dev
            SIM = False
            print(json.dumps({"ev": "probe", "addr": INA_ADDR, "found": True,
                              "cal": dev.cal}))
            return
        print(json.dumps({"ev": "probe", "addr": INA_ADDR, "found": False}))
    except Exception as e:
        print(json.dumps({"ev": "error", "where": "ina226", "msg": str(e)}))
    sensor = FakeINA226()
    SIM = True


class Button:
    """单按键: poll() 返回 "short" / "long" / None。

    按下期间锁存, 松开时才上报短按; 按住超过 long_ms 上报一次长按,
    长按后松开不再补短按。接 GND 按下, 内部上拉。
    """

    def __init__(self, pin_no, long_ms=1000):
        self.pin = machine.Pin(pin_no, machine.Pin.IN, machine.Pin.PULL_UP)
        self.long_ms = long_ms
        self.prev = 1
        self.down_at = 0
        self.long_fired = False

    def poll(self):
        v = self.pin.value()
        now = time.ticks_ms()
        event = None
        if v == 0 and self.prev == 1:            # 按下
            self.down_at = now
            self.long_fired = False
        elif v == 0 and self.prev == 0:          # 按住
            if (not self.long_fired and
                    time.ticks_diff(now, self.down_at) >= self.long_ms):
                self.long_fired = True
                event = "long"
        elif v == 1 and self.prev == 0:          # 松开
            if not self.long_fired:
                event = "short"
        self.prev = v
        return event


def setup_led():
    global led
    led = machine.Pin(LED_PIN, machine.Pin.OUT)
    led.value(0)


def led_blink(times, on_ms, off_ms):
    if led is None:
        return
    for _ in range(times):
        led.value(1)
        time.sleep_ms(on_ms)
        led.value(0)
        time.sleep_ms(off_ms)


def led_hold(ms):
    if led is None:
        return
    led.value(1)
    time.sleep_ms(ms)
    led.value(0)


# ===================== 显示 =====================
def setup_display():
    global oled
    spi = machine.SPI(2, baudrate=8000000, polarity=0, phase=0,
                      sck=machine.Pin(OLED_SCK),
                      mosi=machine.Pin(OLED_MOSI),
                      miso=machine.Pin(OLED_MISO))
    oled = ssd1306.SSD1306_SPI(128, 64, spi,
                               machine.Pin(OLED_DC, machine.Pin.OUT),
                               machine.Pin(OLED_RES, machine.Pin.OUT),
                               machine.Pin(OLED_CS, machine.Pin.OUT))
    oled.rotate(1 if OLED_FLIP else 0)


def cn(ch, x, y):
    """在 (x, y) 画一个 16x16 汉字。

    字形来自板上 cjk16.bin, 由 cjkfont 二分查找后按需读取;
    不在 GB2312 的字显示 "?"。framebuf 的 MONO_HLSB 与字库生成格式一致。
    """
    data = cjkfont.glyph(ch)
    if data is None:
        oled.text("?", x + 4, y + 4, 1)
        return
    buf = framebuf.FrameBuffer(bytearray(data), 16, 16, framebuf.MONO_HMSB)
    oled.blit(buf, x, y)


def cns(text, x, y):
    """连续画一串汉字, 每个 16 像素宽。"""
    for ch in text:
        cn(ch, x, y)
        x += 16


# ---- 各个界面: 每个函数负责清屏、绘制、show(), 不保存状态 ----
def scr_boot():
    """开机页: 标题 + INA226 状态(真机显示 CAL, 模拟模式显示 SIM)。"""
    _switch("boot")
    oled.fill(0)
    cns("电池内阻测试", 0, 0)
    if SIM:
        cns("模拟模式", 0, 22)
        oled.text("INA226 not found", 0, 46, 1)
    else:
        cns("就绪", 0, 22)
        oled.text("INA226  CAL %d" % sensor.cal, 0, 46, 1)
    oled.show()


def scr_idle(u, i):
    """待机页: 实时 U / I / 功率, 提示按 START 开始。"""
    global _idle_key
    full = _switch("idle")
    key = ("%.3f" % u, "%.4f" % i, "%.2f" % (u * i))
    if not full and key == _idle_key:
        return
    _idle_key = key
    oled.fill(0)
    cns("电压", 0, 0)
    oled.text("%.3fV" % u, 42, 4, 1)
    cns("电流", 0, 16)
    oled.text("%.4fA" % i, 42, 20, 1)
    cns("功率", 0, 32)
    oled.text("%.2fW" % (u * i), 42, 36, 1)
    cns("短按开始", 0, 48)
    if SIM:
        oled.text("SIM", 104, 0, 1)
    oled.show()


def scr_rec(n, u, i, status="等待稳定"):
    """采集页: 第 n 组, 实时 U/I, 显示自动记录状态。"""
    global _rec_key
    full = _switch("rec")
    key = (n, "%.3f" % u, "%.4f" % i, status)
    if not full and key == _rec_key:
        return
    _rec_key = key
    oled.fill(0)
    cn("第", 0, 0)
    oled.text("%d/%d" % (n, POINTS), 18, 0, 1)
    cn("组", 62, 0)
    oled.text("%.3fV" % u, 0, 18, 1)
    oled.text("%.4fA" % i, 64, 18, 1)
    cns(status, 0, 32)
    cns("长按撤销", 0, 48)
    cns("短按完成", 64, 48)
    if SIM:
        oled.text("SIM", 104, 0, 1)
    oled.show()


def scr_recorded(n, u, i):
    """记录成功提示页: 显示点号与刚记录的 U、I, 停留 0.7 秒。"""
    _switch("recorded")
    oled.fill(0)
    cns("已记录", 0, 0)
    oled.text("n = %d" % n, 0, 22, 1)
    oled.text("U = %.4f V" % u, 0, 34, 1)
    oled.text("I = %.5f A" % i, 0, 46, 1)
    oled.show()


def scr_undone(n):
    """撤销提示页, 停留 0.6 秒; n 是刚被撤销的点号, 下次记录会复用它。"""
    _switch("undone")
    oled.fill(0)
    cns("已撤销", 0, 8)
    oled.text("n = %d" % n, 0, 30, 1)
    oled.show()


def scr_done():
    """完成页第 1 屏: 点数 + 板载文件名; PREV/NEXT 翻到散点页。"""
    _switch("done")
    oled.fill(0)
    cns("采集完成", 0, 0)
    oled.text("N=%d" % len(pts), 0, 18, 1)
    if saved_name:
        cns("已保存", 0, 32)
        oled.text(saved_name.split(".")[0], 52, 36, 1)
    cns("短按重测", 0, 48)
    cns("长按图表", 64, 48)
    oled.show()


def scr_graph():
    """完成页第 2 屏: 把已采点画成 U-I 散点(无拟合线, 拟合在电脑端做)。"""
    _switch("graph")
    oled.fill(0)
    cns("伏安曲线", 0, 0)
    oled.text("2/2", 104, 4, 1)
    x0, x1 = 10, 124
    ytop, ybot = 20, 58
    oled.line(x0, ytop, x0, ybot, 1)
    oled.line(x0, ybot, x1, ybot, 1)

    imax = 0.0
    umin = None
    umax = None
    for p in pts:
        if p["I"] > imax:
            imax = p["I"]
        if umin is None or p["U"] < umin:
            umin = p["U"]
        if umax is None or p["U"] > umax:
            umax = p["U"]
    if imax <= 0.0 or umin is None:
        oled.show()
        return
    span = umax - umin
    if span < 0.002:
        span = 0.002
    umin -= span * 0.1
    umax += span * 0.1

    def px(i):
        v = x0 + int((i / imax) * (x1 - x0))
        return v if v < x1 else x1

    def py(u):
        v = ybot - int(((u - umin) / (umax - umin)) * (ybot - ytop))
        if v < ytop:
            v = ytop
        if v > ybot:
            v = ybot
        return v

    for p in pts:
        oled.fill_rect(px(p["I"]), py(p["U"]), 2, 2, 1)
    oled.show()


def show_hold(ms):
    """阻塞显示 ms 毫秒(用于"已记录/已撤销"提示), 期间不响应按键。"""
    t_end = time.ticks_add(time.ticks_ms(), ms)
    while time.ticks_diff(t_end, time.ticks_ms()) > 0:
        time.sleep_ms(20)


# ===================== 计算 =====================
def trimmed(vals):
    """去极值平均。

    REC_SAMPLES 个读数排序后去掉最大最小各两个再平均, 用来压掉偶发的
    尖峰(接触抖动、开关电弧之类)。样本不足 8 个时直接平均。
    """
    v = sorted(vals)
    if len(v) >= 8:
        v = v[2:-2]
    return sum(v) / len(v)


def emit(ev, **kv):
    """串口输出一行 JSON, 供上位机 log_serial.py 解析。"""
    kv["ev"] = ev
    print(json.dumps(kv))


def save_run():
    """把本轮数据写成板上 runN.json, 返回文件名(失败返回 None)。

    数据按点编号平铺成键: U0/I0 … U19/I19, 每个值都有自己的名字, 不用数组。
    文件序号存在 runcount.txt 里, 掉电后继续累加。
    """
    try:
        n = 1
        try:
            with open("runcount.txt") as f:
                n = int(f.read().strip()) + 1
        except Exception:
            pass
        name = "run%d.json" % n

        data = {}
        for p in pts:
            data["U%d" % p["n"]] = p["U"]
            data["I%d" % p["n"]] = p["I"]

        obj = {
            "meta": {
                "sim": SIM,
                "shunt_ohms": SHUNT_OHMS,
                "cal": getattr(sensor, "cal", 0),
                "avg": INA_AVG,
                "conv_us": INA_CONV_US,
                "target": POINTS,
                "count": len(pts),
                "samples": REC_SAMPLES,
                "gap_ms": REC_GAP_MS,
            },
            "data": data,
        }
        with open(name, "w") as f:
            f.write(json.dumps(obj))
        with open("runcount.txt", "w") as f:
            f.write(str(n))
        return name
    except Exception as e:
        emit("error", where="save", msg=str(e))
        return None


# ===================== 采集流程 =====================
def read_sensor():
    """读一次 (端电压 V, 电流 A), 读失败返回 None。

    INA226 模块的 VBUS 多半接在分流电阻之后, 读到的电压比电池端电压低
    I*Rshunt; 放电时电流寄存器为正, 所以补上 I*SHUNT_OHMS。
    VBUS 飞线到电池正极时把 BUS_SENSE 改成 "battery", 不做修正。
    """
    try:
        u, i = sensor.read()
    except OSError:
        return None
    if BUS_SENSE == "after_shunt" and not SIM:
        u = u + i * SHUNT_OHMS
    return u, i


def capture_point():
    """按确认时瞬时取 REC_SAMPLES 次读数(约 0.3s), 去极值平均成一个点。"""
    us = []
    iv = []
    for _ in range(REC_SAMPLES):
        r = read_sensor()
        if r is None:
            return None
        us.append(r[0])
        iv.append(r[1])
        time.sleep_ms(REC_GAP_MS)
    return trimmed(us), trimmed(iv)


def _stable():
    """窗口填满且电压/电流波动都在阈值内。"""
    if len(_win) < STABLE_N:
        return False
    us = [p[0] for p in _win]
    iv = [p[1] for p in _win]
    return (max(us) - min(us) < STABLE_U and
            max(iv) - min(iv) < STABLE_I)


def _changed():
    """相对上一个记录点, 读数变化超过了重新武装阈值。"""
    return (abs(u_disp - rec_u) > REARM_U or
            abs(i_disp - rec_i) > REARM_I)


def begin_run():
    """开始新一轮: 清空数据, 发出 run 事件, 进入采集页。"""
    global state, pts, next_n, saved_name, page, armed
    pts = []
    del _u_hist[:]
    del _i_hist[:]
    del _win[:]
    armed = True
    next_n = 0
    saved_name = None
    page = 0
    if SIM:
        sensor.set_load(0)
    emit("run", sim=SIM)
    state = "rec"


def record_point():
    """记录当前点: 采样 -> 存 pts -> 串口 pt 事件 -> 闪灯 + "已记录"。

    采满 POINTS 个点自动结束。SIM 下记录后自动跳到下一档电流,
    模拟"拧了一下电阻箱", 让自动记录流程能跑起来。
    """
    global state, pts, next_n, rec_u, rec_i
    r = capture_point()
    if r is None:
        emit("error", where="read", msg="INA226 lost")
        state = "idle"
        return
    u, i = r
    n = next_n
    pts.append({"n": n, "U": round(u, 5), "I": round(i, 6)})
    emit("pt", n=n, U=round(u, 5), I=round(i, 6))
    next_n = n + 1
    rec_u, rec_i = u, i
    if SIM and next_n < len(sensor.SCHEDULE):
        sensor.set_load(next_n)
    led_blink(2, 80, 80)
    scr_recorded(n, u, i)
    show_hold(700)
    if next_n >= POINTS:
        finish_run()


def undo_point():
    """撤销最后一个点, 点号回退, 下次记录复用这个编号。"""
    global next_n, rec_u, rec_i
    if not pts:
        return
    p = pts.pop()
    next_n = p["n"]
    if pts:
        rec_u, rec_i = pts[-1]["U"], pts[-1]["I"]
    emit("undo", n=p["n"])
    led_blink(1, 300, 0)
    scr_undone(p["n"])
    show_hold(600)


def finish_run():
    """结束本轮: 存 runN.json, 发 done 事件, 进入完成页。"""
    global state, saved_name, page
    if not pts:
        state = "idle"
        return
    saved_name = save_run()
    page = 0
    emit("done", n=len(pts), file=saved_name)
    state = "done"
    led_hold(800)


def run_loop():
    """主循环: 单按键 + 自动记录。

    - 传感器每 200ms 读一次, 屏幕数字做 8 次滑动平均
    - 采集中: 连续 STABLE_MS 毫秒读数波动在阈值内 -> 自动记录一个点
    - 记录后等读数变化超过 REARM_* 阈值 -> 重新进入等稳定
    - 串口 live 事件每 500ms 发一次
    - 采样和"已记录/已撤销"提示是阻塞的, 那期间不响应按键
    """
    global state, pts, next_n, page, saved_name, u_disp, i_disp, armed
    last_sensor = 0
    last_draw = 0
    last_live = 0

    while True:
        now = time.ticks_ms()

        if state in ("idle", "rec"):
            if time.ticks_diff(now, last_sensor) >= 200:
                r = read_sensor()
                if r is not None:
                    _u_hist.append(r[0])
                    _i_hist.append(r[1])
                    if len(_u_hist) > DISP_N:
                        _u_hist.pop(0)
                        _i_hist.pop(0)
                    u_disp = sum(_u_hist) / len(_u_hist)
                    i_disp = sum(_i_hist) / len(_i_hist)
                    if state == "rec":
                        _win.append((u_disp, i_disp))
                        if len(_win) > STABLE_N:
                            _win.pop(0)
                last_sensor = now
            if time.ticks_diff(now, last_live) >= 500:
                emit("live", U=round(u_disp, 5), I=round(i_disp, 6))
                last_live = now

        if state == "idle":
            if time.ticks_diff(now, last_draw) >= 200:
                scr_idle(u_disp, i_disp)
                last_draw = now
            if btn.poll() == "short":
                begin_run()
                last_draw = 0
                last_live = 0

        elif state == "rec":
            if time.ticks_diff(now, last_draw) >= 200:
                scr_rec(next_n, u_disp, i_disp,
                        "等待稳定" if armed else "请拧变阻")
                last_draw = now
            ev = btn.poll()
            if ev == "short":
                finish_run()
                last_draw = 0
                continue
            elif ev == "long":
                undo_point()
                armed = True
                del _win[:]
                last_draw = 0
                continue
            if armed:
                if _stable():
                    armed = False
                    record_point()
                    del _win[:]
                    last_draw = 0
            else:
                if _changed():
                    armed = True
                    del _win[:]
                    last_draw = 0

        elif state == "done":
            if time.ticks_diff(now, last_draw) >= 300:
                if page == 0:
                    scr_done()
                else:
                    scr_graph()
                last_draw = now
            ev = btn.poll()
            if ev == "short":
                begin_run()
                last_draw = 0
                last_live = 0
            elif ev == "long":
                page = 1 - page
                last_draw = 0

        time.sleep_ms(10)


def main():
    """初始化外设 -> 开机页 -> 进入主循环。"""
    global btn
    setup_display()
    try:
        cjkfont.load()
    except Exception as e:
        # 字库文件缺失时界面会显示 "?", 但采集功能仍可用
        print(json.dumps({"ev": "error", "where": "font", "msg": str(e)}))
    setup_sensor()
    setup_led()
    btn = Button(BTN, BTN_LONG_MS)
    scr_boot()
    emit("boot", sim=SIM, shunt_ohms=SHUNT_OHMS, addr=INA_ADDR,
         cal=getattr(sensor, "cal", 0), avg=INA_AVG, conv_us=INA_CONV_US,
         target=POINTS, samples=REC_SAMPLES, gap_ms=REC_GAP_MS)
    time.sleep_ms(800)
    if AUTO_START:
        begin_run()
    run_loop()


try:
    main()
except KeyboardInterrupt:
    pass
