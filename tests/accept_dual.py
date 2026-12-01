# -*- coding: utf-8 -*-
"""双签层验收（离线桩）：两宿主各跑各签、三向比对、同钥匙拒、篡改拒、push 默认 disabled。

模型不签名不填表：runner 是确定性验证器桩，签名/比对/汇总全部由运行时侧模块完成。
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from audit import dual, push, runtime, store  # noqa: E402
from audit.canonical import canonical_json, sha256_bytes  # noqa: E402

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
ENV = {"os": "Windows-11-10.0.26100", "python": "3.13.14", "admin": False, "notes": "双签离线桩"}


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
        "schema": "contract-freeze/v3", "contract_id": "CT-20261201-dual", "version": "v1",
        "profile": "solo", "frozen_at": STAMP, "frozen_by": "accept-dual",
        "target": {"name": "golden-snapshot", "sha256": target_sha, "manifest": "MANIFEST.sha256"},
        "auditor": {"agent": "codex", "agent_version": "0.1", "model": "gpt-6.2-sol",
                    "model_snapshot": "gpt-6.2-sol-2026-11-15", "runtime": "plain",
                    "system_prompt_sha256": SHA_A, "network": False},
        "verifier_bundle": {"name": "v3-bundle", "sha256": runtime.sha256_json(verifier_hashes),
                            "files": sorted(verifier_hashes)},
        "milestone": "M1", "valid_from": STAMP, "valid_until": "2027-01-01T00:00:00+08:00",
        "scope": {"in": sorted(digest), "out": []},
        "clauses": [clause(x) for x in ("P-000", "P-001", "P-002", "P-003", "C-001", "P-004", "P-005")],
        "inputs": {"allowed": sorted(digest) + ["contract.json"],
                   "forbidden": ["reasoning", "sessions", "configs", "credentials"]},
        "output_schema": "contract-audit-result/v3",
    }
    base_sha = runtime.sha256_json(contract)
    contract["signing_anchor"] = base_sha
    return contract, base_sha


def runner(clause, snapshot):
    return {"verdict": "pass", "expected": "条目数 1 == 结论文件数 1", "actual": "1 / 1",
            "evidence": [{"path": "INDEX.md", "start_line": 1,
                          "quote": "- [0001](conclusions/0001.md)"}], "reason_code": ""}


def run_host(snap, contract, contract_sha, vh, key_dir):
    os.makedirs(key_dir, exist_ok=True)  # generate_key 不自建目录，调用侧保证存在
    return runtime.run(snap, contract, contract_sha, runner,
                       verifier_hashes=vh, environment=ENV, key_dir=key_dir)


def main():
    root = tempfile.mkdtemp(prefix="dual-accept-")
    snap, digest = make_fixture(root)
    vh = {"c001.py": sha256_bytes("stub-verifier")}
    ok, target_sha, _ = runtime.snapshot_fingerprint(snap, digest)
    if not ok:
        print("[FAIL] golden 快照不完整")
        return 1
    contract, contract_sha = make_contract(digest, target_sha, vh)

    results_root = os.path.join(root, "results")
    ra, ka = run_host(snap, contract, contract_sha, vh, os.path.join(root, "keys", "a"))
    rb, kb = run_host(snap, contract, contract_sha, vh, os.path.join(root, "keys", "b"))
    store.store_result(ra, ka, results_root, "host-a")
    store.store_result(rb, kb, results_root, "host-b")
    run_dir = os.path.join(results_root, contract["contract_id"], store.run_id(ra))
    bundle, cmp = dual.aggregate(run_dir)

    ok1 = (len(bundle["signatures"]) == 2 and all(s["verified"] for s in bundle["signatures"]))
    print("[OK] 两个宿主各自验签通过" if ok1 else "[FAIL] 验签未通过")
    if not ok1:
        return 1

    ok2 = all([cmp["verdicts_equal"], cmp["contract_equal"], cmp["target_equal"], cmp["rollup_equal"]])
    print("[OK] verdicts/contract/target/rollup 四项比对一致" if ok2 else "[FAIL] 四项比对不一致")
    if not ok2:
        return 1

    ok3 = bundle["dual_signed"] is True and bundle["threshold"] == 2
    print("[OK] 双签 bundle: dual_signed=true, threshold=2" if ok3 else "[FAIL] 双签 bundle 异常")
    if not ok3:
        return 1
    store.write_bundle(run_dir, bundle, cmp)

    rc, kc = run_host(snap, contract, contract_sha, vh, os.path.join(root, "keys", "same"))
    rd, kd = run_host(snap, contract, contract_sha, vh, os.path.join(root, "keys", "same"))
    same_root = os.path.join(root, "results-samekey")
    store.store_result(rc, kc, same_root, "host-a")
    store.store_result(rd, kd, same_root, "host-b")
    b2, c2 = dual.aggregate(os.path.join(same_root, contract["contract_id"], store.run_id(rc)))
    ok4 = c2["keys_distinct"] is False and b2["dual_signed"] is False
    print("[OK] 不同 keyid 校验通过（同钥匙签两次被拒）" if ok4 else "[FAIL] 同钥匙未被拒绝")
    if not ok4:
        return 1

    rb_path = os.path.join(run_dir, "host-b", "result.json")
    with open(rb_path, encoding="utf-8") as f:
        obj = json.load(f)
    obj["target"]["name"] = "tampered"
    with open(rb_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_json(obj) + "\n")
    b3, _ = dual.aggregate(run_dir)
    ok5 = b3["dual_signed"] is False and any(not s["verified"] for s in b3["signatures"])
    print("[OK] 篡改一份 result 后 dual_signed=false" if ok5 else "[FAIL] 篡改未被发现")
    if not ok5:
        return 1

    receipt = push.push(run_dir)
    ok6 = receipt["enabled"] is False and receipt["pushed"] is False
    print("[OK] GIT 适配器默认 disabled，接口可调用" if ok6 else "[FAIL] push 接口异常")
    print("DUAL ACCEPT OK" if ok6 else "DUAL ACCEPT FAIL")
    return 0 if ok6 else 1


if __name__ == "__main__":
    sys.exit(main())
