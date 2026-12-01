# -*- coding: utf-8 -*-
"""P2 验收调试辅助（tools/ 不进对齐集合）。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
import accept_P2 as a  # noqa: E402
from audit import runtime  # noqa: E402


def runner(clause, snapshot):
    return {"verdict": "pass", "expected": "e", "actual": "a",
            "evidence": [{"path": "INDEX.md", "start_line": 1,
                          "quote": "- [0001](conclusions/0001.md)"}], "reason_code": ""}


def main():
    root = tempfile.mkdtemp(prefix="p2-debug-")
    snap, digest = a.make_fixture(root)
    vh = {"c001.py": a.sha256_bytes("stub")}
    ok, target, detail = runtime.snapshot_fingerprint(snap, digest)
    print("snapshot ok", ok, detail)
    contract, contract_sha = a.make_contract(digest, target, vh)
    result, _ = runtime.run(snap, contract, contract_sha, runner, verifier_hashes=vh,
                            environment={"os": "x", "python": "3", "admin": False, "notes": ""})
    print("rollup", result["rollup"])
    print("summary", result["summary"])
    print("violations", result["violations"])
    for row in result["results"]:
        print(row["clause"], row["verdict"], row["actual"][:100])


if __name__ == "__main__":
    main()
