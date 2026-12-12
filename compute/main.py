# -*- coding: utf-8 -*-
"""伏安法拟合: U = E - I*R, 最小二乘 + MAD 残差清洗。

用法:
    python compute/main.py                     # 自动读 data/run*.json
    python compute/main.py data/run9.json      # 指定文件(可以传多个)
    python compute/main.py --no-clean ...      # 不做清洗(对照用)
"""
import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE.parent / "data"


def load_points(path):
    """支持两种 JSON: 采集器格式 runs[].data, 板上格式 meta/data。"""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if "runs" in doc:
        run = doc["runs"][0]
        d, n = run["data"], run.get("n")
        meta = dict(doc.get("device", {}))
        meta.update({k: v for k, v in run.items() if k != "data"})
    else:
        d = doc["data"]
        n = doc.get("meta", {}).get("count")
        meta = dict(doc.get("meta", {}))
    if n is None:
        n = sum(1 for k in d if k.startswith("U"))
    I = np.array([d["I%d" % i] for i in range(n)], dtype=float)
    U = np.array([d["U%d" % i] for i in range(n)], dtype=float)
    return I, U, meta


def fit(I, U):
    """最小二乘拟合 U = E - R*I, 返回 (R, E)。"""
    A = np.vstack([I, np.ones_like(U)]).T
    coeff, *_ = np.linalg.lstsq(A, U, rcond=None)
    return -coeff[0], coeff[1]


def clean_mask(I, U, R, E):
    """残差 MAD 找脏点; 阈值下限 3 mV(单点噪声约 0.6 mV)。"""
    res_mv = (U - (E - R * I)) * 1000
    mad = 1.4826 * np.median(np.abs(res_mv - np.median(res_mv)))
    thr = max(3.0, 5 * mad)
    return np.abs(res_mv - np.median(res_mv)) <= thr, thr


def main():
    ap = argparse.ArgumentParser(description="伏安法拟合电池内阻")
    ap.add_argument("files", nargs="*", help="runN.json 路径; 省略则读 data/run*.json")
    ap.add_argument("--no-clean", action="store_true", help="不剔除可疑点")
    args = ap.parse_args()

    files = args.files or sorted(glob.glob(str(DATA_DIR / "run*.json")))
    if not files:
        sys.exit("没有找到数据文件: %s" % (DATA_DIR / "run*.json"))

    Rs, Es = [], []
    for path in files:
        I, U, meta = load_points(path)
        R0, E0 = fit(I, U)
        if args.no_clean:
            keep = np.ones(len(I), dtype=bool)
            R, E = R0, E0
        else:
            keep, _ = clean_mask(I, U, R0, E0)
            R, E = fit(I[keep], U[keep])
        Rs.append(R)
        Es.append(E)
        print("%s  (n=%d%s)" % (Path(path).name, len(I),
                                ", 模拟数据" if meta.get("sim") else ""))
        print("  清洗前: R = %.2f mΩ, E = %.4f V" % (R0 * 1000, E0))
        print("  清洗后: R = %.2f mΩ, E = %.4f V  (保留 %d/%d 点)"
              % (R * 1000, E, int(keep.sum()), len(I)))
        if (~keep).any():
            print("  剔除点号: %s"
                  % ", ".join("#%d" % i for i in np.where(~keep)[0]))

    if len(files) > 1:
        print("\n%d 轮合计: R 平均 = %.2f mΩ, E 中位数 = %.4f V"
              % (len(files), float(np.mean(Rs)) * 1000, float(np.median(Es))))


if __name__ == "__main__":
    main()
