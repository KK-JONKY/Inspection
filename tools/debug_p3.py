# -*- coding: utf-8 -*-
"""P3 验收调试辅助。"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(HERE, "tests"))
from fixture_builder import build  # noqa: E402

VDIR = os.path.join(HERE, "src", "audit", "verifiers")
PAIRS = [("P-001", "p001.py"), ("P-003", "p003.py"), ("C-001", "c001.py"),
         ("C-002", "c002.py"), ("C-003", "c003.py"), ("C-004", "c004.py"),
         ("C-005", "c005.py"), ("C-006", "c006.py")]


def main():
    root = tempfile.mkdtemp(prefix="p3-debug-")
    for clause, verifier in PAIRS:
        snap = build(root, clause)
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(VDIR, verifier), snap],
                           capture_output=True)
        print(clause, "rc", r.returncode, "out", r.stdout.decode("utf-8", "replace")[:300],
              "err", r.stderr.decode("utf-8", "replace")[:200])


if __name__ == "__main__":
    main()
