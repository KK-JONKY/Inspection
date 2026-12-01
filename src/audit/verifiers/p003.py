# -*- coding: utf-8 -*-
"""P-003：输入顶层条目 ⊆ 允许集合；禁止项零出现。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit  # noqa: E402

ALLOWED = {"INDEX.md", "conclusions", "claims.jsonl", "receipts", "allowlist.txt",
           "toolchain.lock.json", "releases.jsonl", "raw", "MANIFEST.sha256"}
FORBIDDEN = {"reasoning", "sessions", "configs", "credentials"}


def main():
    snap = sys.argv[1]
    top = set(os.listdir(snap))
    bad = sorted((top & FORBIDDEN) | (top - ALLOWED))
    items = sorted(top)
    emit("P-003", "pass" if not bad else "fail", "顶层条目在允许集合内，禁止项零出现",
         "0 出现" if not bad else "越界: " + ",".join(bad),
         [{"path": "MANIFEST.sha256", "start_line": 1}],
         "" if not bad else "OUT_OF_SCOPE", (len(items), len(items), len(bad)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
