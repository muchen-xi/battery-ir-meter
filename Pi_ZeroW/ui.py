# -*- coding: utf-8 -*-
"""屏幕界面 (树莓派, Pillow 直接画中文)。"""
import os

from PIL import ImageFont

import config


def find_font():
    for path in config.FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    raise SystemExit(
        "找不到中文字体。装 fonts-noto-cjk, 或把 ttf 放到 ~/fonts/ 下。")


class UI:
    def __init__(self, disp):
        self.d = disp
        path = find_font()
        self.f = ImageFont.truetype(path, 16)
        self.fs = ImageFont.truetype(path, 12)

    def _line(self, s, y, small=False, x=0):
        self.d.text(s, x, y, self.fs if small else self.f)

    def idle(self, u, i, sim):
        d = self.d
        d.clear()
        self._line("电压 %.3fV" % u, 0)
        self._line("电流 %.4fA" % i, 16)
        self._line("功率 %.2fW" % (u * i), 32)
        self._line("短按开始", 50, small=True)
        if sim:
            d.text("SIM", 104, 0, self.fs)
        d.show()

    def rec(self, n, status, u, i, sim):
        d = self.d
        d.clear()
        self._line("第 %d/%d 组" % (n, config.POINTS), 0)
        self._line("U %.3fV" % u, 16)
        self._line("I %.4fA" % i, 32)
        self._line(status, 50, small=True)
        if sim:
            d.text("SIM", 104, 0, self.fs)
        d.show()

    def recorded(self, n, u, i):
        d = self.d
        d.clear()
        self._line("已记录 n=%d" % n, 0)
        self._line("U %.4fV" % u, 20)
        self._line("I %.5fA" % i, 38)
        d.show()

    def undone(self, n):
        d = self.d
        d.clear()
        self._line("已撤销", 8)
        self._line("n = %d" % n, 30)
        d.show()

    def done(self, n, name):
        d = self.d
        d.clear()
        self._line("采集完成 N=%d" % n, 0)
        if name:
            self._line(name.split(".")[0], 18)
        self._line("短按重测", 50, small=True)
        d.text("长按图表", 64, 50, self.fs)
        d.show()

    def graph(self, pts):
        d = self.d
        d.clear()
        self._line("伏安曲线", 0, small=True)
        x0, x1 = 10, 124
        ytop, ybot = 18, 58
        d.line(x0, ytop, x0, ybot)
        d.line(x0, ybot, x1, ybot)
        if not pts:
            d.show()
            return
        imax = max(p["I"] for p in pts)
        umin = min(p["U"] for p in pts)
        umax = max(p["U"] for p in pts)
        if imax <= 0:
            d.show()
            return
        span = max(umax - umin, 0.002)
        umin -= span * 0.1
        umax += span * 0.1
        for p in pts:
            x = x0 + int(p["I"] / imax * (x1 - x0))
            y = ybot - int((p["U"] - umin) / (umax - umin) * (ybot - ytop))
            d.fill_rect(x, y, 2, 2)
        d.show()
