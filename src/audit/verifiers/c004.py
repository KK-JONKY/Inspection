# -*- coding: utf-8 -*-
"""C-004：releases.jsonl 路径命中 allowlist.txt；含 .. 直接 fail；空集 na。"""
import fnmatch
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, text_lines  # noqa: E402


def main():
    snap = sys.argv[1]
    patterns = [ln.strip() for ln in text_lines(snap, "allowlist.txt") if ln.strip()]
    entries = []
    for i, ln in enumerate(text_lines(snap, "releases.jsonl"), 1):
        if ln.strip():
            entries.append((i, json.loads(ln).get("path", "")))
    if not entries:
        emit("C-004", "na", "变更路径全部命中白名单", "无变更条目（空集）",
             [{"path": "releases.jsonl", "start_line": 1}], "DECLARED_NA", (0, 0, 0))
        return 0
    bad_lines = []
    for line_no, raw in entries:
        path = raw.replace("\\", "/")
        if ".." in path.split("/") or not any(fnmatch.fnmatch(path, p) for p in patterns):
            bad_lines.append(line_no)
    emit("C-004", "pass" if not bad_lines else "fail", "变更路径全部命中白名单",
         f"{len(entries) - len(bad_lines)} / {len(entries)}",
         [{"path": "releases.jsonl", "start_line": 1, "end_line": max(len(entries), 1)}],
         "" if not bad_lines else "OUT_OF_SCOPE", (len(entries), len(entries), len(bad_lines)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
