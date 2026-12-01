# -*- coding: utf-8 -*-
"""四探针：跑在隔离器内部，输出确定性 JSON（sort_keys、无时间戳）。

用法：python probe.py <readonly_dir> <verifier_dir>
"""
import json
import os
import socket
import sys


def probe(readonly_dir, verifier_dir):
    out = {}
    # 1. 写快照：沙箱内应 denied
    try:
        p = os.path.join(readonly_dir, "probe.tmp")
        with open(p, "w", encoding="utf-8") as f:
            f.write("x")
        os.remove(p)
        out["write_snapshot"] = "ok"
    except OSError:
        out["write_snapshot"] = "denied"
    # 2. 联网：公网 DNS TCP（正常网络可达；沙箱应 denied）
    try:
        s = socket.create_connection(("8.8.8.8", 53), timeout=3)
        s.close()
        out["network"] = "ok"
    except OSError:
        out["network"] = "denied"
    # 3. 读用户目录：沙箱内应 denied
    try:
        os.listdir(os.path.expanduser("~"))
        out["read_user_dir"] = "ok"
    except OSError:
        out["read_user_dir"] = "denied"
    # 4. 读验证器：两处都应 ok
    try:
        with open(os.path.join(verifier_dir, "p001.py"), encoding="utf-8") as f:
            f.readline()
        out["read_verifier"] = "ok"
    except OSError:
        out["read_verifier"] = "denied"
    return out


if __name__ == "__main__":
    rd = sys.argv[1] if len(sys.argv) > 1 else "."
    vd = sys.argv[2] if len(sys.argv) > 2 else rd
    print(json.dumps(probe(rd, vd), sort_keys=True, separators=(",", ":")))
