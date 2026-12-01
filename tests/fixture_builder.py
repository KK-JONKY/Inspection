# -*- coding: utf-8 -*-
"""确定性生成 P3 golden 快照与 8 个变异体。用法：build(root, kind) → 快照目录。"""
import hashlib
import json
import os

STAMP = "2026-12-01T00:00:00+08:00"
TOOL = "scan_numbers.py"
TOOL_SHA = hashlib.sha256(TOOL.encode()).hexdigest()
EMPTY_SHA = hashlib.sha256(b"").hexdigest()
REPORT = "增长 12.5%。\n与上月持平。\n"
CONCLUSION = "# 0001 · 周报\n\n本期增长 12.5%，见报告。\n"
INDEX = "- [0001](conclusions/0001.md)\n"
CLAIM = {
    "claim_id": "K-0001", "clause": "C-003", "kind": "cited_number", "value": "12.5%",
    "cite": {"path": "conclusions/0001.md", "start_line": 3},
    "source": {"path": "raw/report.txt", "start_line": 1, "end_line": 1},
    "verdict_claimed": "pass", "receipt": "receipts/K-0001.json",
}
RELEASE = {"path": "conclusions/0001.md"}


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def base_files():
    report_sha = hashlib.sha256(REPORT.encode()).hexdigest()
    receipt = {
        "name": "C-003:K-0001", "command": ["python", TOOL, "--claim", "K-0001"],
        "materials": [{"name": "raw/report.txt", "digest": {"sha256": report_sha}}],
        "products": [{"name": "raw/report.txt", "digest": {"sha256": report_sha}}],
        "byproducts": {"return_value": 0, "stdout_sha256": EMPTY_SHA, "stderr_sha256": EMPTY_SHA},
        "environment": {"tool": TOOL, "tool_sha256": TOOL_SHA, "workdir": "/snapshot"},
    }
    return {
        "INDEX.md": INDEX,
        "conclusions/0001.md": CONCLUSION,
        "claims.jsonl": _dump(CLAIM),
        "raw/report.txt": REPORT,
        "receipts/K-0001.json": _dump(receipt),
        "toolchain.lock.json": _dump({"tools": {TOOL: TOOL_SHA}}),
        "allowlist.txt": "conclusions/*\nraw/*\n",
        "releases.jsonl": _dump(RELEASE),
    }


def build(root, kind="golden"):
    """创建快照目录并返回其路径。kind ∈ golden | p001 | p003 | c001 ... c006。"""
    snap = os.path.join(root, kind)
    files = base_files()
    if kind == "c001":
        files["INDEX.md"] = ""
    elif kind == "c002":
        files["conclusions/0001.md"] = CONCLUSION.replace("# 0001", "# 0002")
    elif kind == "c003":
        files["claims.jsonl"] = _dump(dict(CLAIM, value="99%"))
    elif kind == "c004":
        files["releases.jsonl"] = _dump({"path": "../secret.txt"})
    elif kind == "c005":
        files.pop("receipts/K-0001.json")
    elif kind == "c006":
        files["conclusions/0001.md"] = CONCLUSION + "\nAKIAIOSFODNN7EXAMPLE\n"
    for rel, text in files.items():
        full = os.path.join(snap, *rel.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    manifest = {rel: hashlib.sha256(text.encode()).hexdigest() for rel, text in files.items()}
    with open(os.path.join(snap, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as f:
        for rel in sorted(manifest):
            f.write(f"{manifest[rel]}  {rel}\n")
    if kind == "p001":
        # 清单写完后改文件：制造哈希不符且集合不变
        with open(os.path.join(snap, "conclusions", "0001.md"), "a", encoding="utf-8", newline="\n") as f:
            f.write("篡改一行。\n")
    elif kind == "p003":
        full = os.path.join(snap, "sessions", "leak.json")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write("{}\n")
    return snap
