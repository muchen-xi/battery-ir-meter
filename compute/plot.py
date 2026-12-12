# -*- coding: utf-8 -*-
"""伏安法测量结果画图：U-I 散点 + 参考线 + 残差图。

说明: 图里的参考线只是画图用的快速最小二乘; 正式拟合用 compute/main.py 的结果,
      可以把 --r-mohm / --emf 传进来, 图上就画你算的那条线。

用法:
    python compute/plot.py                              # 默认画 data/run9.json
    python compute/plot.py --file data/run10.json
    python compute/plot.py --file data/run9.json --out docs/results/run9.png
    python compute/plot.py --r-mohm 469.0 --emf 12.2798 # 用自己拟合的值画线
    python compute/plot.py --light

支持两种 JSON 格式:
    采集器格式  {"runs": [{"data": {"U0":...}, "n":...}]}
    板上格式    {"meta": {...}, "data": {"U0":...}}
"""
import argparse
import json
import os
from pathlib import Path

import numpy as np

import matplotlib
matplotlib.use("Agg")                 # 只出图不弹窗
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = Path(__file__).resolve().parent

# ---- 中文字体 ----
FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",              # 微软雅黑
    "C:/Windows/Fonts/simhei.ttf",            # 黑体
    "C:/Windows/Fonts/Deng.ttf",              # 等线
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def setup_font():
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            font_manager.fontManager.addfont(path)
            name = font_manager.FontProperties(fname=path).get_name()
            plt.rcParams["font.family"] = name
            break
    plt.rcParams["axes.unicode_minus"] = False


def load_points(path, run_idx):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if "runs" in doc:
        run = doc["runs"][run_idx]
        d, n = run["data"], run.get("n")
        meta = dict(doc.get("device", {}))
    elif "data" in doc:
        d = doc["data"]
        n = doc.get("meta", {}).get("count")
        meta = dict(doc.get("meta", {}))
    else:
        raise SystemExit("不认识的 JSON 结构: 需要 runs[] 或 data 字段")
    if n is None:
        n = sum(1 for k in d if k.startswith("U"))
    I = np.array([d["I%d" % i] for i in range(n)], dtype=float)
    U = np.array([d["U%d" % i] for i in range(n)], dtype=float)
    return I, U, meta


def quick_fit(I, U):
    A = np.vstack([I, np.ones_like(I)]).T
    (slope, intercept), *_ = np.linalg.lstsq(A, U, rcond=None)
    return -slope, intercept


def main():
    ap = argparse.ArgumentParser(description="伏安法 U-I 与残差图")
    ap.add_argument("--file", default=str(HERE.parent / "data" / "run9.json"))
    ap.add_argument("--run", type=int, default=0, help="runs[] 里第几轮, 默认 0")
    ap.add_argument("--out", default=None,
                    help="输出图片路径, 默认 compute/plots/<文件名>.png")
    ap.add_argument("--r-mohm", type=float, default=None, help="自己拟合的内阻, mΩ")
    ap.add_argument("--emf", type=float, default=None, help="自己拟合的电动势, V")
    ap.add_argument("--light", action="store_true", help="浅色主题")
    ap.add_argument("--dpi", type=int, default=180)
    args = ap.parse_args()

    setup_font()
    I, U, meta = load_points(args.file, args.run)

    if args.r_mohm is not None and args.emf is not None:
        R, E = args.r_mohm / 1000.0, args.emf
        line_note = "参考线: 手动传入"
    else:
        R, E = quick_fit(I, U)
        line_note = "参考线: 快速最小二乘(画图用)"

    res = U - (E - R * I)
    res_mv = res * 1000.0
    mad = 1.4826 * np.median(np.abs(res_mv - np.median(res_mv)))
    thr = max(3.0, 5.0 * mad)                    # 3mV 下限, 与清洗脚本一致
    outlier = np.abs(res_mv - np.median(res_mv)) > thr

    # ---- 配色 ----
    if args.light:
        bg, fg, grid = "#ffffff", "#24292f", "#d0d7de"
        c_point, c_line, c_bad = "#0969da", "#bf3989", "#cf222e"
    else:
        bg, fg, grid = "#0d1117", "#c9d1d9", "#21262d"
        c_point, c_line, c_bad = "#58a6ff", "#f0883e", "#f85149"
    plt.rcParams.update({
        "figure.facecolor": bg,
        "axes.facecolor": bg,
        "savefig.facecolor": bg,
        "text.color": fg,
        "axes.labelcolor": fg,
        "xtick.color": fg,
        "ytick.color": fg,
        "axes.edgecolor": grid,
    })

    fig, (ax, axr) = plt.subplots(
        2, 1, figsize=(9.6, 5.4), sharex=True,          # 16:9
        gridspec_kw={"height_ratios": [3.0, 1.3], "hspace": 0.08})
    fig.subplots_adjust(left=0.075, right=0.985, top=0.92, bottom=0.105)

    # ---- 上图: U-I ----
    ax.scatter(I, U, s=28, c=c_point, edgecolors="none", zorder=3,
               label="测量点")
    if outlier.any():
        ax.scatter(I[outlier], U[outlier], s=48, facecolors="none",
                   edgecolors=c_bad, linewidths=1.4, zorder=4,
                   label="可疑点 |残差| > %.1f mV" % thr)
    II = np.array([0.0, I.max() * 1.02])
    ax.plot(II, E - R * II, color=c_line, lw=1.6, zorder=2, label="拟合线")
    ax.set_ylabel("端电压 U (V)")
    ax.grid(True, color=grid, lw=0.6)
    ax.tick_params(direction="out", length=3)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    title = "伏安法内阻测量   N = %d" % len(I)
    if meta.get("sim"):
        title += "   (模拟数据)"
    ax.set_title(title, fontsize=13, pad=10)
    ax.legend(loc="upper right", frameon=False, fontsize=9)

    ax.text(0.02, 0.06,
            "R = %.2f mΩ    E = %.4f V\n%s\n残差 σ = %.2f mV, 最大 %.2f mV"
            % (R * 1000.0, E, line_note, res_mv.std(), np.abs(res_mv).max()),
            transform=ax.transAxes, fontsize=9, va="bottom",
            bbox=dict(boxstyle="round,pad=0.4", facecolor=bg,
                      edgecolor=grid, alpha=0.9))

    # ---- 下图: 残差 ----
    axr.axhspan(-thr, thr, color=c_line, alpha=0.08, lw=0)
    axr.axhline(0.0, color=grid, lw=0.8)
    axr.scatter(I, res_mv, s=20, c=c_point, edgecolors="none", zorder=3)
    if outlier.any():
        axr.scatter(I[outlier], res_mv[outlier], s=40, facecolors="none",
                    edgecolors=c_bad, linewidths=1.4, zorder=4)
    axr.set_xlabel("电流 I (A)")
    axr.set_ylabel("残差 (mV)")
    axr.grid(True, color=grid, lw=0.6)
    axr.tick_params(direction="out", length=3)
    for s in ("top", "right"):
        axr.spines[s].set_visible(False)

    out = args.out
    if out is None:
        stem = Path(args.file).stem
        out = str(HERE / "plots" / ("%s_run%d.png" % (stem, args.run)))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=args.dpi)                  # 整幅输出, 保持 16:9
    plt.close(fig)

    print("图片: %s" % out)
    print("R = %.2f mΩ, E = %.4f V  (%s)" % (R * 1000.0, E, line_note))
    print("残差: σ = %.2f mV, 最大 = %.2f mV, 可疑点 %d 个 (阈值 %.1f mV)"
          % (res_mv.std(), np.abs(res_mv).max(), outlier.sum(), thr))
    if outlier.any():
        idx = np.where(outlier)[0]
        print("可疑点编号: %s" % ", ".join("#%d" % i for i in idx))


if __name__ == "__main__":
    main()
