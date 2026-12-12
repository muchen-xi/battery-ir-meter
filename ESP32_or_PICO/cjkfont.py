# -*- coding: utf-8 -*-
"""完整 GB2312 16x16 点阵字库的运行时查找。

板上文件(与本文件同目录):
    cjk16.bin    6763 个汉字字形, 每字 32 字节, 低位在左
                 (板上用 framebuf.MONO_HMSB 绘制; 本固件里 MONO_HLSB 是高位在左)
    cjk_cps.bin  按码点升序的 Unicode 码点表, uint16 小端,
                 第 i 项对应 cjk16.bin 里偏移 i*32 的字形

用法:
    import cjkfont
    cjkfont.load()
    data = cjkfont.glyph("阻")     # bytes(32) 或 None(不在 GB2312)

任意 GB2312 汉字都能显示, 加界面文字不需要重新生成字库;
只有超出 GB2312 的生僻字会返回 None。
"""
from array import array

GLYPH_FILE = "cjk16.bin"
INDEX_FILE = "cjk_cps.bin"
GLYPH_BYTES = 32

_cps = None
_glyphfile = None
_cache = {}


def load(glyph_file=GLYPH_FILE, index_file=INDEX_FILE):
    """加载码点表(约 13.5KB RAM), 并打开字形文件。

    字形本身不全部读进内存: 6763 个字约 216KB, ESP32 放不下,
    改为每次按偏移 seek 读 32 字节, 配合 glyph() 里的缓存使用。
    """
    global _cps, _glyphfile
    if _cps is None:
        f = open(index_file, "rb")
        data = f.read()
        f.close()
        # MicroPython 的 array 没有 frombytes(); 直接把 bytes 交给构造函数,
        # 会按 2 字节一组解释成 uint16。ESP32 是小端, 与生成文件一致。
        _cps = array("H", data)
    if _glyphfile is None:
        _glyphfile = open(glyph_file, "rb")
    _cache.clear()


def _index(cp):
    """在升序码点表里二分查找, 返回下标(即字形序号), 找不到返回 -1。"""
    cps = _cps
    lo = 0
    hi = len(cps) - 1
    while lo <= hi:
        mid = (lo + hi) >> 1
        v = cps[mid]
        if v == cp:
            return mid
        if v < cp:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1


def glyph(ch):
    """返回该字的 32 字节字形(MONO_HLSB), 不在 GB2312 返回 None。

    缓存最近用过的 120 个字, 界面每帧重绘时基本不碰 flash;
    flash 读失败(文件被删/重传)时重新打开再读一次。
    """
    g = _cache.get(ch)
    if g is not None:
        return g
    if _cps is None:
        load()
    idx = _index(ord(ch))
    if idx < 0:
        return None
    global _glyphfile
    try:
        _glyphfile.seek(idx * GLYPH_BYTES)
        g = _glyphfile.read(GLYPH_BYTES)
    except Exception:
        _glyphfile = open(GLYPH_FILE, "rb")
        _glyphfile.seek(idx * GLYPH_BYTES)
        g = _glyphfile.read(GLYPH_BYTES)
    if len(_cache) > 120:
        _cache.clear()
    _cache[ch] = g
    return g
