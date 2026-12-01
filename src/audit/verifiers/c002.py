# -*- coding: utf-8 -*-
"""C-002：结论文件首行匹配编号模式，且编号 == 文件名数字（列全）。"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, manifest, text_lines  # noqa: E402

PATTERN = re.compile(r"^# ([0-9]{4}) · .+$")


def main():
    snap = sys.argv[1]
    man = manifest(snap)
    files = [p for p in man if re.fullmatch(r"conclusions/[0-9]{4}\.md", p)]
    bad, evidence = [], []
    for rel in files:
        lines = text_lines(snap, rel)
        first = lines[0] if lines else ""
        m = PATTERN.match(first)
        if not m or m.group(1) != re.search(r"([0-9]{4})\.md$", rel).group(1):
            bad.append(rel)
            evidence.append({"path": rel, "start_line": 1, "quote": first})
    emit("C-002", "pass" if not bad else "fail", "全部结论文件首行编号与文件名一致",
         f"{len(files) - len(bad)} / {len(files)}" if not bad else "不符: " + ",".join(bad),
         evidence or [{"path": files[0], "start_line": 1}] if files else [],
         "" if not bad else "MISMATCH", (len(files), len(files), len(bad)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
