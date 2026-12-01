# -*- coding: utf-8 -*-
"""HOSTB 验收：Codex 编排金丝雀（docs/HOSTB-宿主B接入与Codex编排.md §6）。

两次复现 stdout 字节一致才通过（纪律：验收复现）。
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, HERE)

from audit import codex_layer, dual, runtime  # noqa: E402
from audit.canonical import sha256_file, sha256_json  # noqa: E402
import e2e_contract  # noqa: E402
import fixture_builder  # noqa: E402

VD = os.path.join(ROOT, "src", "audit", "verifiers")


def plain_runner(clause, snapshot):
    vf = os.path.join(VD, clause.lower().replace("-", "") + ".py")
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", vf, snapshot],
                        capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("verifier exit %d" % r.returncode)
    return json.loads(r.stdout.decode("utf-8"))


def main():
    tmp = tempfile.mkdtemp(prefix="codex-accept-")
    ok_all = True

    text = codex_layer.run_codex(ROOT, "运行下面这条命令，然后把命令的 stdout 原样作为你的最终回复完整返回，"
                                 "不要任何解释、代码块标记或其他文字：\n"
                                 '"%s" -X utf8 -B -c "print(21*2)"' % sys.executable)
    ok1 = text.strip() == "42"
    print("[OK] 冒烟金丝雀：codex 中继逐字 42" if ok1 else "[FAIL] 冒烟: " + text[:120])
    ok_all &= ok1

    snap, cpath, contract = e2e_contract.build_e2e(tmp)
    result, d = codex_layer.run_host(cpath, snap, os.path.join(tmp, "results"),
                                     os.path.join(tmp, "keys", "b"))
    ok2 = result["rollup"] == "satisfied" and result["summary"]["pass"] == 12
    print("[OK] golden 经 codex 编排：12 条全 pass，rollup=satisfied" if ok2 else
          "[FAIL] golden: " + json.dumps({"rollup": result["rollup"],
                                          "summary": result["summary"]}, ensure_ascii=False))
    ok_all &= ok2

    mut = fixture_builder.build(tmp, "c003")
    out = codex_layer.make_runner(ROOT)("C-003", mut)
    ok3 = isinstance(out, dict) and out.get("verdict") == "fail"
    print("[OK] 变异金丝雀：c003 经 codex 编排 C-003 判 fail（防编造）" if ok3 else
          "[FAIL] 变异: " + json.dumps(out, ensure_ascii=False)[:160])
    ok_all &= ok3

    contract_sha = sha256_json({k: v for k, v in contract.items() if k != "signing_anchor"})
    vh = {fn: sha256_file(os.path.join(VD, fn))
          for fn in sorted(os.listdir(VD))
          if fn.endswith(".py") and fn not in ("__init__.py", "common.py")}
    import platform  # noqa: E402
    keydir = os.path.join(tmp, "keys", "a")
    os.makedirs(keydir, exist_ok=True)
    plain, _ = runtime.run(snap, contract, contract_sha, plain_runner,
                           verifier_hashes=vh,
                           environment={"os": platform.platform()[:60],
                                        "python": platform.python_version(),
                                        "admin": False, "notes": "plain direct"},
                           key_dir=keydir)
    ok4 = dual.verdicts_sha256(result) == dual.verdicts_sha256(plain)
    print("[OK] codex 编排与 plain 直跑 verdicts_sha256 一致" if ok4 else
          "[FAIL] 比对不一致")
    ok_all &= ok4

    print("CODEX ACCEPT OK" if ok_all else "CODEX ACCEPT FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
