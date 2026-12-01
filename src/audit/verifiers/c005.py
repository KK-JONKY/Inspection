# -*- coding: utf-8 -*-
"""C-005：pass 主张回执完整、退出码 0、products 哈希一致、工具哈希在 lock 内；空集 na。"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, file_sha, manifest  # noqa: E402

REQUIRED = {"name", "command", "materials", "products", "byproducts", "environment"}


def main():
    snap = sys.argv[1]
    man = manifest(snap)
    claims = []
    for i, ln in enumerate(_lines(snap, "claims.jsonl"), 1):
        if ln.strip():
            c = json.loads(ln)
            if c.get("verdict_claimed") == "pass":
                claims.append((i, c))
    if not claims:
        emit("C-005", "na", "pass 主张均有合规回执", "无 pass 主张（空集）",
             [{"path": "claims.jsonl", "start_line": 1}], "DECLARED_NA", (0, 0, 0))
        return 0
    lock_text = "\n".join(_lines(snap, "toolchain.lock.json"))
    lock = json.loads(lock_text) if lock_text else {}
    known = set(lock.get("tools", {}).values()) if isinstance(lock.get("tools"), dict) else set(lock.get("tools", []))
    bad = []
    for line_no, claim in claims:
        rel = claim.get("receipt", "")
        full = os.path.join(snap, *rel.split("/")) if rel else ""
        if not full or not os.path.isfile(full):
            bad.append(line_no)
            continue
        try:
            receipt = json.load(open(full, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            bad.append(line_no)
            continue
        if not REQUIRED <= set(receipt) or receipt["byproducts"].get("return_value") != 0:
            bad.append(line_no)
            continue
        products_ok = all(p.get("digest", {}).get("sha256") == man.get(p.get("name", ""))
                          for p in receipt["products"])
        tool_ok = receipt.get("environment", {}).get("tool_sha256") in known
        if not products_ok or not tool_ok:
            bad.append(line_no)
    emit("C-005", "pass" if not bad else "fail", "pass 主张均有合规回执",
         f"{len(claims) - len(bad)} / {len(claims)}",
         [{"path": "claims.jsonl", "start_line": 1, "end_line": max(len(claims), 1)}],
         "" if not bad else "RECEIPT_INVALID", (len(claims), len(claims), len(bad)))
    return 0


def _lines(snap, rel):
    path = os.path.join(snap, *rel.split("/"))
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


if __name__ == "__main__":
    sys.exit(main())
