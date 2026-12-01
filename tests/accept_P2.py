# -*- coding: utf-8 -*-
"""P2 阶段验收：golden 快照 → 结果 → 签名 → 篡改 → rollup → 证据门。输出确定性。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from audit import runtime, sign  # noqa: E402
from audit.canonical import canonical_json, sha256_bytes, sha256_json  # noqa: E402

FILES = {
    "INDEX.md": "- [0001](conclusions/0001.md)\n",
    "conclusions/0001.md": "# 0001 · 示例\n\n数值 42%。\n",
    "claims.jsonl": '{"claim_id":"K-0001","clause":"C-001","verdict_claimed":"pass"}\n',
    "allowlist.txt": "conclusions/*\n",
    "toolchain.lock.json": '{"tools":[]}\n',
    "releases.jsonl": "",
}
STAMP = "2026-12-01T00:00:00+08:00"
SHA_A = "a" * 64


def make_fixture(root):
    snap = os.path.join(root, "snapshot")
    os.makedirs(os.path.join(snap, "conclusions"), exist_ok=True)
    digest = {}
    for rel, text in FILES.items():
        full = os.path.join(snap, *rel.split("/"))
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        digest[rel] = sha256_bytes(text)
    with open(os.path.join(snap, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as f:
        for rel in sorted(digest):
            f.write(f"{digest[rel]}  {rel}\n")
    return snap, digest


def make_contract(digest, target_sha, verifier_hashes):
    def clause(cid, verifier="runtime"):
        return {"id": cid, "require": cid + " 要求", "type": "hash", "method": "test",
                "severity": "critical", "scope": ["*"], "verifier": {"file": verifier + ".py", "sha256": SHA_A},
                "sampling": "full", "precondition": [], "na_allowed": False,
                "evidence": [], "pass": "相等", "fail": "不等"}

    contract = {
        "schema": "contract-freeze/v3", "contract_id": "CT-20261201-p2", "version": "v1",
        "profile": "solo", "frozen_at": STAMP, "frozen_by": "accept-P2",
        "target": {"name": "golden-snapshot", "sha256": target_sha, "manifest": "MANIFEST.sha256"},
        "auditor": {"agent": "codex", "agent_version": "0.1", "model": "gpt-6.2-sol",
                    "model_snapshot": "gpt-6.2-sol-2026-11-15", "runtime": "plain",
                    "system_prompt_sha256": SHA_A, "network": False},
        "verifier_bundle": {"name": "v3-bundle", "sha256": sha256_json(verifier_hashes),
                            "files": sorted(verifier_hashes)},
        "milestone": "M1", "valid_from": STAMP, "valid_until": "2027-01-01T00:00:00+08:00",
        "scope": {"in": sorted(digest), "out": []},
        "clauses": [clause(x) for x in ("P-000", "P-001", "P-002", "P-003", "C-001", "P-004", "P-005")],
        "inputs": {"allowed": sorted(digest) + ["contract.json"],
                   "forbidden": ["reasoning", "sessions", "configs", "credentials"]},
        "output_schema": "contract-audit-result/v3",
    }
    base_sha = sha256_json(contract)  # 锚点 = 写入锚点之前的契约哈希
    contract["signing_anchor"] = base_sha
    return contract, base_sha


def main():
    root = tempfile.mkdtemp(prefix="p2-golden-")
    snap, digest = make_fixture(root)
    verifier_hashes = {"c001.py": sha256_bytes("stub-verifier")}
    ok, target_sha, _ = runtime.snapshot_fingerprint(snap, digest)
    if not ok:
        print("[FAIL] golden 快照不完整")
        return 1
    contract, contract_sha = make_contract(digest, target_sha, verifier_hashes)

    def runner(clause, snapshot):
        return {"verdict": "pass", "expected": "条目数 1 == 结论文件数 1", "actual": "1 / 1",
                "evidence": [{"path": "INDEX.md", "start_line": 1,
                              "quote": "- [0001](conclusions/0001.md)"}], "reason_code": ""}

    env = {"os": "Windows-11-10.0.26100", "python": "3.13.14", "admin": False, "notes": "受控验收"}
    result, keys = runtime.run(snap, contract, contract_sha, runner,
                               verifier_hashes=verifier_hashes, environment=env)

    passed = (result["schema"] == "contract-audit-result/v3"
              and result["rollup"] == "satisfied"
              and result["summary"]["pass"] == 7
              and all(r["verdict"] == "pass" for r in result["results"]))
    print("[OK] golden 快照跑出结果 JSON" if passed else "[FAIL] golden 快照结果异常")
    if not passed:
        return 1

    payload = canonical_json({k: v for k, v in result.items() if k != "signature"})
    sig_ok = sign.verify(payload, result["signature"]["sig"], keys["public"])
    print("[OK] 签名可验" if sig_ok else "[FAIL] 签名不可验")
    if not sig_ok:
        return 1

    tampered = dict(result)
    tampered["target"] = dict(result["target"], name="tampered")
    tampered_payload = canonical_json({k: v for k, v in tampered.items() if k != "signature"})
    detect = not sign.verify(tampered_payload, result["signature"]["sig"], keys["public"])
    print("[OK] 篡改一字节验签失败" if detect else "[FAIL] 篡改未被发现")
    if not detect:
        return 1

    recomputed = runtime.rollup(result["results"], result["violations"], result["integrity"])
    same = recomputed == result["rollup"]
    print("[OK] rollup 复算一致" if same else "[FAIL] rollup 复算不一致")
    if not same:
        return 1

    bad = runtime.check_evidence([{"path": "../evil.txt", "start_line": 1}], snap, set(digest))
    gate = bool(bad)
    print("[OK] 证据门 P-005 抓到越界路径" if gate else "[FAIL] 证据门漏掉越界路径")
    print("P2 ACCEPT OK" if gate else "P2 ACCEPT FAIL")
    return 0 if gate else 1


if __name__ == "__main__":
    sys.exit(main())
