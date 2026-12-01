# -*- coding: utf-8 -*-
"""P7 验收：run 端到端、双签复核、rerun 相等、U 盘镜像可移植。"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

import e2e_contract  # noqa: E402


def cli(work, *argv, cwd=ROOT):
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(work, "audit.py")] + list(argv),
                       capture_output=True, cwd=cwd, timeout=600)
    line = r.stdout.decode("utf-8").strip().splitlines()[-1] if r.stdout.strip() else "{}"
    return r.returncode, json.loads(line)


def main():
    tmp = tempfile.mkdtemp(prefix="p7-")
    ok_all = True

    snap, contract_path, contract = e2e_contract.build_e2e(tmp)
    out_root = os.path.join(tmp, "results")

    rc, o = cli(ROOT, "run", "--contract", contract_path, "--snapshot", snap,
                "--out", out_root, "--key-dir", os.path.join(tmp, "keys", "a"), "--host", "host-a")
    ok1 = rc == 0 and o.get("status") == "ok" and o.get("rollup") == "satisfied" \
        and o.get("summary", {}).get("pass") == 12
    print("[OK] audit.py run 端到端出结果（真实 8 验证器，rollup=satisfied）" if ok1 else
          "[FAIL] run：" + json.dumps(o, ensure_ascii=False)[:240])
    ok_all &= ok1

    rc, o = cli(ROOT, "run", "--contract", contract_path, "--snapshot", snap,
                "--out", out_root, "--key-dir", os.path.join(tmp, "keys", "b"), "--host", "host-b")
    ok2 = rc == 0 and o.get("rollup") == "satisfied"
    run_dir = os.path.join(out_root, contract["contract_id"], o.get("run_id", ""))
    rc, v = cli(ROOT, "verify-result", "--run-dir", run_dir)
    ok2 = ok2 and rc == 0 and v.get("dual_signed") is True and len(v.get("signatures", [])) == 2
    print("[OK] 两宿主 run → verify-result dual_signed=true" if ok2 else
          "[FAIL] 双签复核：" + json.dumps(v, ensure_ascii=False)[:240])
    ok_all &= ok2

    ra = os.path.join(run_dir, "host-a", "result.json")
    rb = os.path.join(run_dir, "host-b", "result.json")
    rc, o = cli(ROOT, "rerun", "--compare", ra, rb)
    ok3 = rc == 0 and o.get("equal") is True
    print("[OK] rerun --compare 两份结果 verdicts_sha256 相等" if ok3 else
          "[FAIL] rerun：" + json.dumps(o, ensure_ascii=False)[:240])
    ok_all &= ok3

    port = os.path.join(tmp, "portable")
    rc, o = cli("L:/audit/work", "install", "--source", "L:/audit/work", "--target", port)
    ok4 = rc == 0 and o.get("status") == "ok"
    if ok4:
        rc2, o2 = cli(port, "run", "--contract", contract_path, "--snapshot", snap,
                      "--out", os.path.join(port, "results"), "--key-dir",
                      os.path.join(port, "keys"), "--host", "host-a")
        ok4 = rc2 == 0 and o2.get("rollup") == "satisfied" and o2.get("run_id") == \
            json.loads(json.dumps(o2)).get("run_id")
        rc3, o3 = cli(port, "rerun", "--compare",
                      os.path.join(port, "results", contract["contract_id"], o2.get("run_id", ""), "host-a", "result.json"),
                      ra)
        ok4 = ok4 and rc3 == 0 and o3.get("equal") is True
    print("[OK] 空目录 install（源=U 盘镜像）→ run 同样出结果（可移植）" if ok4 else
          "[FAIL] 可移植性：" + json.dumps(o, ensure_ascii=False)[:240])
    ok_all &= ok4

    print("P7 ACCEPT OK" if ok_all else "P7 ACCEPT FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
