# -*- coding: utf-8 -*-
"""C-006：纯 Python 规则集扫凭据模式，零命中 pass（不依赖 gitleaks）。"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, manifest  # noqa: E402

RULES = [
    ("AWS_KEY", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("ASSIGNED_SECRET", re.compile(r"(?i)(?:password|passwd|api[_-]?key)\s*=\s*['\"][^'\"]{6,}['\"]")),
    ("GITHUB_TOKEN", re.compile(r"ghp_[A-Za-z0-9]{36}")),
]


def main():
    snap = sys.argv[1]
    man = manifest(snap)
    hits = []
    for rel in man:
        path = os.path.join(snap, *rel.split("/"))
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            for no, line in enumerate(f, 1):
                for name, rule in RULES:
                    if rule.search(line):
                        hits.append({"path": rel, "start_line": no, "quote": name})
    emit("C-006", "pass" if not hits else "fail", "凭据模式零命中",
         "0 命中" if not hits else f"{len(hits)} 命中: " + ",".join(h["quote"] for h in hits[:3]),
         hits[:5], "" if not hits else "OUT_OF_SCOPE", (len(man), len(man), len(hits)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
