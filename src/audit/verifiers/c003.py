# -*- coding: utf-8 -*-
"""C-003：正文数字串全部登记；每条登记在 source 行区间内逐字命中。"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, manifest, text_lines  # noqa: E402

TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)?%?")


def main():
    snap = sys.argv[1]
    man = manifest(snap)
    claims = []
    for i, ln in enumerate(text_lines(snap, "claims.jsonl"), 1):
        if ln.strip():
            claims.append((i, json.loads(ln)))
    registered = {c.get("value") for _, c in claims if c.get("kind") == "cited_number"}
    tokens = set()
    conclusions = [p for p in man if re.fullmatch(r"conclusions/[0-9]{4}\.md", p)]
    for rel in conclusions:
        lines = text_lines(snap, rel)
        for ln in lines[1:]:
            tokens.update(TOKEN.findall(ln))
    unregistered = sorted(tokens - registered)
    bad_source = []
    for line_no, claim in claims:
        if claim.get("kind") != "cited_number":
            continue
        src = claim.get("source", {})
        rel, start, end = src.get("path", ""), src.get("start_line", 1), src.get("end_line", src.get("start_line", 1))
        body = "\n".join(text_lines(snap, rel)[start - 1:end])
        if rel not in man or str(claim.get("value")) not in body:
            bad_source.append(line_no)
    bad = len(unregistered) + len(bad_source)
    emit("C-003", "pass" if not bad else "fail", "数字全部登记且逐字命中 source",
         f"{len(tokens)} 个数字，未登记 {len(unregistered)}，落空 {len(bad_source)}",
         [{"path": "claims.jsonl", "start_line": 1}], "" if not bad else "MISMATCH",
         (len(tokens) + len(claims), len(tokens) + len(claims) - bad, bad))
    return 0


if __name__ == "__main__":
    sys.exit(main())
