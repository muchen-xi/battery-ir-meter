# -*- coding: utf-8 -*-
"""生成完整 GB2312 16x16 点阵字库, 供 ESP32 运行时按码点查表。

默认优先使用开源字体 Noto Sans SC（SIL OFL 1.1），也可以用 --font 指定任意
CJK 字体。注意：用商业字体（宋体/微软雅黑等）生成的位图随仓库分发可能有
版权风险，公开发布请务必确认字体许可。

用法(PC 上运行, 需要 Pillow):
    python ESP32_or_PICO/tools/build_cjk16.py
    python ESP32_or_PICO/tools/build_cjk16.py --font /path/to/CJK.ttf [--index 0]
    python ESP32_or_PICO/tools/build_cjk16.py --threshold 100

输出到本目录(ESP32_or_PICO/):
    cjk16.bin    —— 6763 个汉字, 每字 32 字节 (低位在左, 板上用 MONO_HMSB 绘制)
    cjk_cps.bin  —— 按码点升序排列的 Unicode 码点表 (uint16 little-endian),
                    第 i 个码点对应 cjk16.bin 里偏移 i*32 的字形

设备上由 cjkfont.py 二分查找后直接 seek 读字形, 任意 GB2312 汉字都能显示,
加界面文字不需要重新生成字库。
"""
import argparse
import os
import struct
import sys

FONT_CANDIDATES = [
    ("C:/Windows/Fonts/NotoSansSC-VF.ttf", None),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", None),
    ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", None),
    ("C:/Windows/Fonts/simsun.ttc", 0),
    ("C:/Windows/Fonts/simhei.ttf", None),
]
SIZE = 16
THRESHOLD = 110

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..")
OUT_GLYPHS = os.path.join(OUT_DIR, "cjk16.bin")
OUT_CPS = os.path.join(OUT_DIR, "cjk_cps.bin")


def gb2312_chars():
    """GB2312 一级+二级汉字 (0xB0A1 ~ 0xF7FE), 按 Unicode 码点排序去重。"""
    seen = {}
    for hi in range(0xB0, 0xF8):
        for lo in range(0xA1, 0xFF):
            try:
                ch = bytes((hi, lo)).decode("gb2312")
            except UnicodeDecodeError:
                continue
            seen[ord(ch)] = ch
    return [seen[cp] for cp in sorted(seen)]


def load_font(path=None, index=None):
    from PIL import ImageFont
    if path is not None:
        return ImageFont.truetype(path, SIZE, index=index or 0)
    for candidate, idx in FONT_CANDIDATES:
        if not os.path.exists(candidate):
            continue
        try:
            if idx is None:
                return ImageFont.truetype(candidate, SIZE)
            return ImageFont.truetype(candidate, SIZE, index=idx)
        except Exception:
            continue
    raise SystemExit("找不到可用字体, 用 --font 指定一个 CJK 字体: %s"
                     % [c for c, _ in FONT_CANDIDATES])


def glyph(ch, font, threshold):
    from PIL import Image, ImageDraw
    canvas = 24
    img = Image.new("L", (canvas, canvas), 0)
    d = ImageDraw.Draw(img)
    bb = d.textbbox((0, 0), ch, font=font)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((canvas - w) // 2 - bb[0], (canvas - h) // 2 - bb[1]),
           ch, font=font, fill=255)
    px = img.crop((4, 4, 20, 20)).load()
    out = bytearray(32)
    for y in range(16):
        for x in range(16):
            if px[x, y] > threshold:
                out[y * 2 + x // 8] |= 1 << (x % 8)
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description="生成 GB2312 16x16 点阵字库")
    ap.add_argument("--font", help="CJK 字体文件路径(默认自动找 Noto/文泉驿/宋体)")
    ap.add_argument("--index", type=int, default=None,
                    help="字体集合(.ttc)里的第几个 face, 默认 0")
    ap.add_argument("--threshold", type=int, default=THRESHOLD,
                    help="二值化阈值 0-255, 默认 %(default)s")
    args = ap.parse_args()

    font = load_font(args.font, args.index)
    chars = gb2312_chars()
    cps = [ord(c) for c in chars]

    glyphs = bytearray()
    for ch in chars:
        glyphs += glyph(ch, font, args.threshold)

    with open(OUT_GLYPHS, "wb") as f:
        f.write(glyphs)
    with open(OUT_CPS, "wb") as f:
        for cp in cps:
            f.write(struct.pack("<H", cp))

    print("字符数: %d" % len(chars))
    print("cjk16.bin    %d 字节" % len(glyphs))
    print("cjk_cps.bin  %d 字节" % (len(cps) * 2))

    # 抽查几个字的点阵, 同时验证码点表与字形一一对应
    for ch in "电池内阻已记录":
        if ch in chars:
            g = glyphs[chars.index(ch) * 32:(chars.index(ch) + 1) * 32]
            print("\n[%s]" % ch)
            for y in range(16):
                row = ""
                for x in range(16):
                    row += "#" if (g[y * 2 + x // 8] >> (x % 8)) & 1 else "."
                print(row)
        else:
            print("\n[%s] 不在 GB2312" % ch)
            sys.exit(1)


if __name__ == "__main__":
    main()
