# -*- coding: utf-8 -*-
"""push CLI 薄壳：推双签 bundle 到私有 GIT 远端。

用法：python tools/push_cli.py --remote <URL> [--run-dir <run目录>] [--branch audit-results]
回执单行 JSON（push-receipt/v1）推送到 stdout；pushed=false 时退出码 1。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(WORK, "src"))

from audit.push import push  # noqa: E402


def main():
    ap = argparse.ArgumentParser(prog="push_cli.py", description="推 bundle 到私有 GIT 远端")
    ap.add_argument("--remote", required=True)
    ap.add_argument("--run-dir", default=os.path.join(
        WORK, "e2e", "results", "CT-20261201-e2e", "c93d5c179063083c"))
    ap.add_argument("--branch", default="audit-results")
    a = ap.parse_args()
    r = push(a.run_dir, remote=a.remote, branch=a.branch, work=WORK)
    print(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0 if r.get("pushed") else 1


if __name__ == "__main__":
    sys.exit(main())
