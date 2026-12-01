# -*- coding: utf-8 -*-
"""验证器公共工具：清单读取、确定性输出。"""
import hashlib
import json
import os
import sys


def emit(clause, verdict, expected, actual, evidence, reason_code, counts):
    obj = {
        "clause": clause, "verdict": verdict, "expected": expected, "actual": actual,
        "evidence": evidence or [], "reason_code": reason_code or "",
        "counts": {"total": counts[0], "checked": counts[1], "failed": counts[2]},
    }
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


def manifest(snapshot):
    out = {}
    with open(os.path.join(snapshot, "MANIFEST.sha256"), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if len(line) >= 66 and line[64:66] == "  ":
                out[line[66:]] = line[:64]
    return dict(sorted(out.items()))


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def text_lines(snapshot, rel):
    path = os.path.join(snapshot, *rel.split("/"))
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()
