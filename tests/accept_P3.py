# -*- coding: utf-8 -*-
"""P3 阶段验收：golden 全 pass、8 变异全抓、两次 stdout 字节相同。"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fixture_builder import build  # noqa: E402

VERIFIERS = [
    ("P-001", "p001.py"), ("P-003", "p003.py"),
    ("C-001", "c001.py"), ("C-002", "c002.py"), ("C-003", "c003.py"),
    ("C-004", "c004.py"), ("C-005", "c005.py"), ("C-006", "c006.py"),
]
VDIR = os.path.join(HERE, "..", "src", "audit", "verifiers")


def run(verifier, snapshot):
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(VDIR, verifier), snapshot],
                       capture_output=True)
    return r.returncode, r.stdout, r.stderr.decode("utf-8", "replace")


def main():
    root = tempfile.mkdtemp(prefix="p3-fixtures-")
    golden = build(root, "golden")
    first, second, golden_ok = [], [], True
    for clause, verifier in VERIFIERS:
        rc, out, err = run(verifier, golden)
        try:
            obj = json.loads(out.decode("utf-8"))
        except Exception:  # noqa: BLE001
            obj = {}
        golden_ok &= (rc == 0 and obj.get("clause") == clause and obj.get("verdict") == "pass")
        first.append(out)
        rc2, out2, _ = run(verifier, golden)
        second.append(out2)
    print("[OK] 8 个验证器 golden 全 pass" if golden_ok else "[FAIL] golden 未全 pass")
    if not golden_ok:
        return 1

    caught = []
    for clause, verifier in VERIFIERS:
        # 条款 ID（P-001）归一化为夹具 kind（p001）；夹具只认小写无连字符
        mutant = build(root, clause.lower().replace("-", ""))
        rc, out, err = run(verifier, mutant)
        try:
            obj = json.loads(out.decode("utf-8"))
        except Exception:  # noqa: BLE001
            obj = {}
        caught.append((clause, rc == 0 and obj.get("verdict") == "fail"))
    ok2 = all(v for _, v in caught)
    print("[OK] 8 个变异体全部被对应当条款抓到" if ok2 else
          "[FAIL] 漏掉: " + ",".join(c for c, v in caught if not v))
    if not ok2:
        return 1

    deterministic = first == second
    print("[OK] 两次 golden stdout 字节相同" if deterministic else "[FAIL] stdout 不一致")
    print("P3 ACCEPT OK" if deterministic else "P3 ACCEPT FAIL")
    return 0 if deterministic else 1


if __name__ == "__main__":
    sys.exit(main())
