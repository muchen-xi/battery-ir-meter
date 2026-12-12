# -*- coding: utf-8 -*-
"""串口采集器: 读固件输出的 JSONL, 存成逐点标注的结构化 JSON。

用法:
    pip install pyserial
    python ESP32_or_PICO/tools/log_serial.py --port COM5

    没有 INA226 时固件会自动进入模拟模式, 本工具照常记录,
    device.sim = true 标明数据来源。

输出:
    data/measure_20261127_213000.json

结构:
    {
      "captured_at": "2026-11-27 21:30:00",
      "port": "COM5",
      "device": {"sim": false, "shunt_ohms": 0.1, "cal": 2048, ...},
      "runs": [
        {
          "started_at": "2026-11-27 21:30:00",
          "data": {"U0": 11.9962, "I0": 0.100541, "U1": 11.99436, "I1": 0.140724, ...},
          "n": 20,
          "file": "run1.json"
        }
      ]
    }

固件的 live 事件只用于终端实时预览, 不进文件。
"""
import argparse
import datetime
import json
import os
import sys


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Collector:
    def __init__(self, path, port):
        self.path = path
        self.doc = {
            "captured_at": now_str(),
            "port": port,
            "device": {},
            "runs": [],
        }
        self.cur = None
        self.raw = []
        self.live_open = False
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def flush(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.doc, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def end_live(self):
        if self.live_open:
            sys.stdout.write("\n")
            sys.stdout.flush()
            self.live_open = False

    def handle(self, line):
        line = line.strip()
        if not line:
            return
        try:
            ev = json.loads(line)
        except ValueError:
            print("  [raw] %s" % line)
            return
        kind = ev.get("ev")

        if kind == "live":
            sys.stdout.write("\r  live   U=%9.5f V   I=%9.6f A   "
                             % (ev.get("U") or 0.0, ev.get("I") or 0.0))
            sys.stdout.flush()
            self.live_open = True
            return

        self.raw.append(ev)

        if kind in ("boot", "probe"):
            if kind == "boot":
                self.doc["device"] = {k: ev.get(k) for k in
                                      ("sim", "shunt_ohms", "cal", "avg",
                                       "conv_us", "target", "samples",
                                       "gap_ms")}
                self.end_live()
                print("[device] %s" % json.dumps(self.doc["device"],
                                                 ensure_ascii=False))
            elif ev.get("found") is False:
                self.end_live()
                print("[probe] 未响应, 固件将进入模拟模式")
            self.flush()

        elif kind == "run":
            self.cur = {
                "started_at": now_str(),
                "data": {},
            }
            self.doc["runs"].append(self.cur)
            self.end_live()
            print("\n[run] 开始采集")
            self.flush()

        elif kind == "pt":
            if self.cur is None:
                self.cur = {"started_at": now_str(), "data": {}}
                self.doc["runs"].append(self.cur)
            n = ev.get("n")
            u = ev.get("U")
            i = ev.get("I")
            self.cur["data"]["U%d" % n] = u
            self.cur["data"]["I%d" % n] = i
            self.end_live()
            print("  第 %-3d 组   U=%9.5f V   I=%9.6f A" % (n, u, i))
            self.flush()

        elif kind == "done":
            if self.cur is None:
                self.cur = {"started_at": now_str(), "data": {}}
                self.doc["runs"].append(self.cur)
            self.cur["n"] = ev.get("n")
            self.cur["file"] = ev.get("file")
            self.end_live()
            print("\n[done] 共 %s 个点, 板载文件 /%s" % (ev.get("n"),
                                                        ev.get("file")))
            print("       拟合自己做: 读 %s 里 runs[].data 的 U0/I0 键"
                  % os.path.basename(self.path))
            self.flush()
            self.cur = None

        elif kind == "undo":
            n = ev.get("n")
            if self.cur:
                self.cur["data"].pop("U%d" % n, None)
                self.cur["data"].pop("I%d" % n, None)
            self.end_live()
            print("  (撤销第 %s 组)" % n)
            self.flush()

        elif kind == "error":
            self.end_live()
            print("[error] %s" % ev)


def main():
    ap = argparse.ArgumentParser(description="电池内阻串口采集器")
    ap.add_argument("--port", required=True, help="串口号, 例如 COM5")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--out", default="data", help="输出目录")
    args = ap.parse_args()

    try:
        import serial
    except ImportError:
        print("缺少 pyserial: pip install pyserial")
        return 2

    name = "measure_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(args.out, name)
    col = Collector(path, args.port)
    print("串口 %s @%d  →  %s" % (args.port, args.baud, path))
    print("等待数据... (Ctrl+C 保存退出)")

    ser = serial.Serial(args.port, args.baud, timeout=1)
    try:
        while True:
            raw = ser.readline()
            if not raw:
                continue
            try:
                line = raw.decode("utf-8", "replace")
            except Exception:
                continue
            col.handle(line)
    except KeyboardInterrupt:
        pass
    finally:
        ser.close()
        col.end_live()
        col.flush()
        print("\n已保存: %s" % path)
        if col.raw:
            raw_path = path.replace(".json", ".raw.jsonl")
            with open(raw_path, "w", encoding="utf-8") as f:
                for ev in col.raw:
                    f.write(json.dumps(ev, ensure_ascii=False) + "\n")
            print("原始事件: %s" % raw_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
