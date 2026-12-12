# -*- coding: utf-8 -*-
"""程序演示片的配乐 + 编码（帧由 render.js --page scene_promo.html 生成）。"""
import os
import subprocess
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.join(HERE, "frames_promo")
WAV = os.path.join(HERE, "soundtrack_promo.wav")
OUT = os.path.join(HERE, "电池内阻程序演示.mp4")
FPS = 30
DUR = 72.0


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
        f0 = int(3 * sr)
        env[i0:i0 + f0] *= np.linspace(0, 1, f0)
        env[i1 - f0:i1] *= np.linspace(1, 0, f0)
        return x * env

    A = chord([110.0, 164.81, 220.0, 277.18, 329.63],
              [0.50, 0.32, 0.30, 0.20, 0.12], 0.0, 39.0)
    B = chord([98.0, 146.83, 196.0, 246.94, 293.66],
              [0.50, 0.30, 0.28, 0.20, 0.12], 36.0, DUR)
    pad = (A + B) * (1 + 0.06 * np.sin(2 * np.pi * 0.08 * t))
    pad *= np.clip(t / 4.0, 0, 1) * np.clip((DUR - t) / 5.0, 0, 1) * 0.07

    # 终端行出现时的轻提示音
    tick = np.zeros(n)
    for i in range(12):
        t0 = 36.8 + 0.62 * i
        i0 = int(t0 * sr)
        ln = int(0.14 * sr)
        tt = np.arange(ln) / sr
        tick[i0:i0 + ln] += 0.030 * np.sin(2 * np.pi * 1320 * tt) * np.exp(-tt / 0.03)

    blip = np.zeros(n)
    for k in range(4):
        t0 = 66.0 + 0.22 * k
        i0 = int(t0 * sr)
        ln = int(0.16 * sr)
        tt = np.arange(ln) / sr
        blip[i0:i0 + ln] += 0.028 * np.sin(2 * np.pi * (300 + 40 * k) * tt) * np.exp(-tt / 0.05)

    bell = np.zeros(n)
    i0 = int(64.6 * sr)
    ln = int(2.4 * sr)
    tt = np.arange(ln) / sr
    bell[i0:i0 + ln] += (0.050 * np.sin(2 * np.pi * 392.0 * tt)
                         + 0.028 * np.sin(2 * np.pi * 493.88 * tt)
                         + 0.016 * np.sin(2 * np.pi * 784.0 * tt)) * np.exp(-tt / 0.9)

    mono = pad + tick + blip + bell
    d = int(0.012 * sr)
    right = np.concatenate([np.zeros(d), mono[:-d]])
    stereo = np.stack([mono, right], axis=1)
    peak = float(np.abs(stereo).max())
    if peak > 0:
        stereo = stereo / peak * 0.35

    data = (stereo * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    print("音频:", path)


def main():
    make_audio(WAV)
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(FPS), "-i", os.path.join(FRAMES, "f%05d.png"),
        "-i", WAV,
        "-threads", "4", "-filter_threads", "1",
        "-c:v", "libx264", "-preset", "slow", "-crf", "17",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        OUT,
    ]
    print("ffmpeg:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print("完成:", OUT)


if __name__ == "__main__":
    main()
