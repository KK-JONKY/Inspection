# -*- coding: utf-8 -*-
"""生成端到端真实契约：golden 快照 + P 门 + C 门（真实验证器，bundle 哈希现场算）。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from audit import runtime  # noqa: E402
from audit.canonical import canonical_json, sha256_bytes, sha256_file, sha256_json  # noqa: E402
import fixture_builder  # noqa: E402

STAMP = "2026-12-01T00:00:00+08:00"
VD = os.path.join(ROOT, "src", "audit", "verifiers")
VFILES = sorted(fn for fn in os.listdir(VD)
                if fn.endswith(".py") and fn not in ("__init__.py", "common.py"))


def build_e2e(root):
    """生成 golden 快照与契约文件；返回 (snapshot_dir, contract_path, contract_dict)。"""
    snap = fixture_builder.build(root, "golden")
    manifest = runtime.read_manifest(snap)
    ok, target_sha, _ = runtime.snapshot_fingerprint(snap, manifest)
    if not ok:
        raise RuntimeError("golden 快照不完整: " + target_sha)
    vh = {fn: sha256_file(os.path.join(VD, fn)) for fn in VFILES}

    def gate(cid):
        return {"id": cid, "require": cid + " 要求", "type": "hash", "method": "test",
                "severity": "critical", "scope": ["*"],
                "verifier": {"file": "runtime", "sha256": sha256_bytes("runtime")},
                "sampling": "full", "precondition": [], "na_allowed": False,
                "evidence": [], "pass": "一致", "fail": "不一致"}

    def c(cid):
        return {"id": cid, "require": cid + " 要求", "type": "count", "method": "test",
                "severity": "critical", "scope": ["*"],
                "verifier": {"file": cid.lower().replace("-", "") + ".py",
                             "sha256": vh[cid.lower().replace("-", "") + ".py"]},
                "sampling": "full", "precondition": [], "na_allowed": False,
                "evidence": [], "pass": "一致", "fail": "不一致"}

    contract = {
        "schema": "contract-freeze/v3", "contract_id": "CT-20261201-e2e", "version": "v1",
        "profile": "solo", "frozen_at": STAMP, "frozen_by": "e2e-fixture",
        "target": {"name": "snapshot-golden", "sha256": target_sha, "manifest": "MANIFEST.sha256"},
        "auditor": {"agent": "codex", "agent_version": "0.171.0-alpha.13.2", "model": "gpt-6.2-astra",
                    "model_snapshot": "unpinned", "runtime": "plain",
                    "system_prompt_sha256": sha256_bytes("system-prompt"), "network": False},
        "verifier_bundle": {"name": "v3-bundle-8", "sha256": sha256_json(vh), "files": sorted(vh)},
        "milestone": "M1", "valid_from": STAMP, "valid_until": "2027-01-01T00:00:00+08:00",
        "scope": {"in": sorted(manifest), "out": []},
        "clauses": ([gate(x) for x in ("P-000", "P-001", "P-002", "P-003")]
                    + [c(x) for x in ("C-001", "C-002", "C-003", "C-004", "C-005", "C-006")]
                    + [gate(x) for x in ("P-004", "P-005")]),
        "inputs": {"allowed": sorted(manifest) + ["contract.json"],
                   "forbidden": ["reasoning", "sessions", "configs", "credentials"]},
        "output_schema": "contract-audit-result/v3",
    }
    contract["signing_anchor"] = sha256_json(
        {k: v for k, v in contract.items() if k != "signing_anchor"})
    path = os.path.join(root, "contract-e2e.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_json(contract) + "\n")
    return snap, path, contract
