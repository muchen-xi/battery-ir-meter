# -*- coding: utf-8 -*-
"""把 scene.html 逐帧渲染成 1080p 视频，并合成一条低调的合成配乐。

用法:
    python make_video.py               # 全量渲染 + 编码
    python make_video.py --stills 3,12,28,44,58   # 只导出这些秒的静帧
"""
import argparse
import os
import shutil
import subprocess
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = "file:///" + os.path.join(HERE, "scene.html").replace("\\", "/")
FRAMES = os.path.join(HERE, "frames")
OUT = os.path.join(HERE, "电池内阻实验.mp4")
WAV = os.path.join(HERE, "soundtrack.wav")
FPS = 30
DUR = 70.0


# ---------------- 配乐 ----------------
def make_audio(path):
    sr = 44100
    n = int(DUR * sr)
    t = np.arange(n) / sr

    def chord(freqs, amps, start, end):
        x = np.zeros(n)
        for f, a in zip(freqs, amps):
            x += a * np.sin(2 * np.pi * f * t + 0.7 * a)
            x += 0.10 * a * np.sin(2 * np.pi * 2 * f * t)
        env = np.zeros(n)
        i0, i1 = int(start * sr), int(end * sr)
        env[i0:i1] = 1.0
        f0 = int(3 * sr)  # 3 秒交叉淡入淡出
        env[i0:i0 + f0] *= np.linspace(0, 1, f0)
        env[i1 - f0:i1] *= np.linspace(1, 0, f0)
        return x * env

    A = chord([110.0, 164.81, 220.0, 277.18, 329.63],
              [0.50, 0.32, 0.30, 0.20, 0.12], 0.0, 39.0)
    B = chord([92.5, 138.59, 185.0, 220.0, 277.18],
              [0.50, 0.30, 0.28, 0.20, 0.12], 35.0, DUR)
    pad = (A + B) * (1 + 0.06 * np.sin(2 * np.pi * 0.08 * t))
    pad *= np.clip(t / 4.0, 0, 1) * np.clip((DUR - t) / 5.0, 0, 1) * 0.075

    tick = np.zeros(n)
    for i in range(20):
        t0 = 22.6 + 0.5 * i
        i0 = int(t0 * sr)
        ln = int(0.16 * sr)
        tt = np.arange(ln) / sr
        tick[i0:i0 + ln] += 0.040 * np.sin(2 * np.pi * 1500 * tt) * np.exp(-tt / 0.028)

    blip = np.zeros(n)
    for t0, f in ((53.55, 262), (53.85, 294), (54.15, 330)):
        i0 = int(t0 * sr)
        ln = int(0.18 * sr)
        tt = np.arange(ln) / sr
        blip[i0:i0 + ln] += 0.035 * np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.05)

    bell = np.zeros(n)
    i0 = int(63.4 * sr)
    ln = int(2.4 * sr)
    tt = np.arange(ln) / sr
    bell[i0:i0 + ln] += (0.050 * np.sin(2 * np.pi * 440.0 * tt)
                         + 0.028 * np.sin(2 * np.pi * 554.37 * tt)
                         + 0.016 * np.sin(2 * np.pi * 880.0 * tt)) * np.exp(-tt / 0.9)

    mono = pad + tick + blip + bell

    d = int(0.012 * sr)  # 右声道延迟 12ms，轻微空间感
    right = np.concatenate([np.zeros(d), mono[:-d]])
    stereo = np.stack([mono, right], axis=1)
    peak = float(np.abs(stereo).max())
    if peak > 0:
        stereo = stereo / peak * 0.35  # 很轻的背景音，留足余量

    data = (stereo * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    print("音频:", path)


# ---------------- 渲染 ----------------
def render(stills=None):
    from playwright.sync_api import sync_playwright

    os.makedirs(FRAMES, exist_ok=True)
    total = int(DUR * FPS)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080},
                                device_scale_factor=1)
        page.goto(PAGE)
        page.wait_for_function("window.__ready === true")

        if stills:
            os.makedirs(os.path.join(HERE, "stills"), exist_ok=True)
            for s in stills:
                page.evaluate("t => window.renderAt(t)", s)
                page.wait_for_timeout(60)
                out = os.path.join(HERE, "stills", "t%05.1f.png" % s)
                page.screenshot(path=out)
                print("静帧:", out)
            browser.close()
            return False

        for i in range(total):
            if i % 150 == 0:
                print("frame %d/%d" % (i, total), flush=True)
            page.evaluate("t => window.renderAt(t)", i / FPS)
            page.screenshot(path=os.path.join(FRAMES, "f%05d.png" % i))
        browser.close()
    return True


def encode():
    make_audio(WAV)
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(FPS), "-i", os.path.join(FRAMES, "f%05d.png"),
        "-i", WAV,
        "-c:v", "libx264", "-preset", "slow", "-crf", "17",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        OUT,
    ]
    print("ffmpeg:", " ".join(cmd))
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", default=None, help="逗号分隔的秒数，只导出静帧")
    ap.add_argument("--encode-only", action="store_true", help="帧已由 render.js 渲染好，只做音频与编码")
    ap.add_argument("--keep-frames", action="store_true")
    args = ap.parse_args()

    if args.encode_only:
        encode()
        print("完成:", OUT)
        return

    stills = [float(x) for x in args.stills.split(",")] if args.stills else None
    full = render(stills)
    if not full:
        return
    encode()
    if not args.keep_frames and os.path.isdir(FRAMES):
        shutil.rmtree(FRAMES)
        print("已清理 frames/")
    print("完成:", OUT)


if __name__ == "__main__":
    main()
