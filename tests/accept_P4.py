# -*- coding: utf-8 -*-
"""P4 验收：plain 必过；本机可用隔离器过四探针自检；不可用如实标 untested 记 note。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SELF = os.path.join(HERE, "..", "tools", "selfcheck.py")


def check(kind):
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", SELF, kind],
                       capture_output=True, cwd=os.path.join(HERE, ".."),
                       timeout=300)
    lines = [ln for ln in r.stdout.decode("utf-8").strip().splitlines() if ln.strip()]
    if not lines:
        return {"status": "fail", "reason_code": "NO_OUTPUT",
                "stderr": r.stderr.decode("utf-8", "replace")[:200]}, 1
    return json.loads(lines[-1]), r.returncode


def main():
    ok_all = True

    plain, _ = check("plain")
    ok1 = plain.get("status") == "pass" and plain.get("deterministic") is True
    print("[OK] plain 自检通过（声明一致 + 确定性）" if ok1 else
          "[FAIL] plain 自检失败：" + json.dumps(plain, ensure_ascii=False))
    ok_all &= ok1

    docker, _ = check("docker")
    if docker.get("status") == "untested":
        print("[NOTE] docker：不可用 → untested（本机无 Docker）")
    elif docker.get("status") == "pass":
        print("[OK] docker 四探针全过（含隔离）")
    else:
        print("[FAIL] docker：" + json.dumps(docker, ensure_ascii=False))
        ok_all = False

    ac, _ = check("appcontainer")
    if ac.get("status") == "untested":
        print("[NOTE] appcontainer：不可用 → untested（非管理员，家机复验）")
    elif ac.get("status") == "pass":
        print("[OK] appcontainer 四探针全过（含隔离）")
    else:
        print("[FAIL] appcontainer：" + json.dumps(ac, ensure_ascii=False))
        ok_all = False

    det = plain.get("deterministic") is True
    print("[OK] 跨宿主预演：同一探针命令 plain 两次 stdout 字节相同" if det else
          "[FAIL] plain 确定性失败")
    ok_all &= det

    print("P4 ACCEPT OK" if ok_all else "P4 ACCEPT FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
