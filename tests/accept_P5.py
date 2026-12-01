# -*- coding: utf-8 -*-
"""P5 验收：install 走通、人工清单、bootstrap、selftest、verify-result、rerun。"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

import accept_dual  # noqa: E402  复用夹具与 run_host
from audit import runtime, store  # noqa: E402
from audit.canonical import canonical_json, sha256_bytes  # noqa: E402


def cli(*argv):
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(ROOT, "audit.py")] + list(argv),
                       capture_output=True, cwd=ROOT, timeout=600)
    line = r.stdout.decode("utf-8").strip().splitlines()[-1] if r.stdout.strip() else "{}"
    return r.returncode, json.loads(line)


def main():
    tmp = tempfile.mkdtemp(prefix="p5-")
    ok_all = True

    rc, o = cli("install", "--source", ROOT, "--target", os.path.join(tmp, "work1"))
    ok1 = rc == 0 and o.get("status") == "ok" and o.get("files", 0) > 30
    print("[OK] 空目录一键 install 走通（哈希全对，%s 文件）" % o.get("files", 0) if ok1 else
          "[FAIL] install：" + json.dumps(o, ensure_ascii=False)[:200])
    ok_all &= ok1

    ok2 = "codex" in o.get("manual_list", []) and "docker" in o.get("manual_list", [])
    print("[OK] 可选缺失项进人工清单（codex/docker）" if ok2 else
          "[FAIL] 人工清单异常：" + json.dumps(o.get("manual_list"), ensure_ascii=False))
    ok_all &= ok2

    rc, o = cli("bootstrap", "--source", ROOT, "--target", os.path.join(tmp, "work2"))
    ok3 = rc == 0 and o.get("status") == "ok" and o.get("imports_ok") is True \
        and o.get("selftest", {}).get("status") == "pass"
    print("[OK] bootstrap 结构自检通过" if ok3 else
          "[FAIL] bootstrap：" + json.dumps(o, ensure_ascii=False)[:200])
    ok_all &= ok3

    rc, o = cli("selftest", "--target", os.path.join(tmp, "work1"))
    ok4 = rc == 0 and o.get("status") == "ok" and o.get("result", {}).get("status") == "pass"
    print("[OK] selftest plain 通过" if ok4 else
          "[FAIL] selftest：" + json.dumps(o, ensure_ascii=False)[:200])
    ok_all &= ok4

    snap, digest = accept_dual.make_fixture(tmp)
    vh = {"c001.py": sha256_bytes("stub-verifier")}
    _, target_sha, _ = runtime.snapshot_fingerprint(snap, digest)
    contract, contract_sha = accept_dual.make_contract(digest, target_sha, vh)
    results_root = os.path.join(tmp, "results")
    ra, ka = accept_dual.run_host(snap, contract, contract_sha, vh, os.path.join(tmp, "keys", "a"))
    rb, kb = accept_dual.run_host(snap, contract, contract_sha, vh, os.path.join(tmp, "keys", "b"))
    store.store_result(ra, ka, results_root, "host-a")
    store.store_result(rb, kb, results_root, "host-b")
    run_dir = os.path.join(results_root, contract["contract_id"], store.run_id(ra))

    rc, o = cli("verify-result", "--run-dir", run_dir)
    ok5 = rc == 0 and o.get("status") == "ok" and o.get("dual_signed") is True \
        and len(o.get("signatures", [])) == 2
    print("[OK] verify-result 复核双签 bundle（dual_signed=true）" if ok5 else
          "[FAIL] verify-result：" + json.dumps(o, ensure_ascii=False)[:200])
    ok_all &= ok5

    pa, pb = os.path.join(tmp, "result_a.json"), os.path.join(tmp, "result_b.json")
    with open(pa, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_json(ra) + "\n")
    with open(pb, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_json(rb) + "\n")
    rc, o = cli("rerun", "--compare", pa, pb)
    ok6 = rc == 0 and o.get("equal") is True
    print("[OK] rerun --compare 同输入两次结果相等" if ok6 else
          "[FAIL] rerun：" + json.dumps(o, ensure_ascii=False)[:200])
    ok_all &= ok6

    print("P5 ACCEPT OK" if ok_all else "P5 ACCEPT FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
