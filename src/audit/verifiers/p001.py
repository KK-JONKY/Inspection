# -*- coding: utf-8 -*-
"""P-001：快照逐文件复算 == 清单，集合无多无少。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, file_sha, manifest  # noqa: E402


def main():
    snap = sys.argv[1]
    man = manifest(snap)
    bad = []
    for rel, expected in man.items():
        full = os.path.join(snap, *rel.split("/"))
        if not os.path.isfile(full):
            bad.append("MISSING:" + rel)
        elif file_sha(full) != expected:
            bad.append("HASH_MISMATCH:" + rel)
    found = set()
    for dp, _, fn in os.walk(snap):
        for f in fn:
            found.add(os.path.relpath(os.path.join(dp, f), snap).replace("\\", "/"))
    extra = sorted(found - set(man) - {"MANIFEST.sha256"})
    bad += ["EXTRA:" + x for x in extra]
    emit("P-001", "pass" if not bad else "fail", "逐文件复算 == 清单，集合无多无少",
         f"{len(man)} / {len(man)} 一致" if not bad else ";".join(bad[:5]),
         [{"path": "MANIFEST.sha256", "start_line": 1, "end_line": max(len(man), 1)}],
         "" if not bad else "HASH_MISMATCH", (len(man) + len(extra), len(man), len(bad)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
