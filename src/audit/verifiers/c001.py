# -*- coding: utf-8 -*-
"""C-001：INDEX.md 条目数 == 清单中结论文件数。"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, manifest, text_lines  # noqa: E402

PATTERN = re.compile(r"^- \[.*\]\(conclusions/[0-9]{4}\.md\)$")


def main():
    snap = sys.argv[1]
    man = manifest(snap)
    files = [p for p in man if re.fullmatch(r"conclusions/[0-9]{4}\.md", p)]
    lines = text_lines(snap, "INDEX.md")
    entries = [i + 1 for i, ln in enumerate(lines) if PATTERN.match(ln)]
    ok = len(entries) == len(files) and bool(lines)
    emit("C-001", "pass" if ok else "fail", "INDEX 条目数 == 结论文件数",
         f"条目 {len(entries)} / 结论 {len(files)}",
         [{"path": "INDEX.md", "start_line": 1, "end_line": max(len(lines), 1)}],
         "" if ok else "MISMATCH", (len(files) + len(entries), len(entries), 0 if ok else 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
