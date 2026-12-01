# -*- coding: utf-8 -*-
"""隔离自检：四探针按期望矩阵判定，输出单行 JSON（人读 + 机读）。

用法：python tools/selfcheck.py <plain|docker|appcontainer> [snapshot_dir] [verifier_dir]
缺省 snapshot_dir=tests/，verifier_dir=src/audit/verifiers/。
plain 判定：可跑 + unsandboxed 声明一致 + 两次 stdout 字节相同（不要求隔离）。
docker/appcontainer 判定：四探针全达沙箱期望；不可用 → untested（如实记录）。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from audit.isolators.appcontainer import AppContainerIsolator  # noqa: E402
from audit.isolators.docker import DockerIsolator  # noqa: E402
from audit.isolators.plain import PlainIsolator  # noqa: E402

SANDBOX_EXPECT = {"write_snapshot": "denied", "network": "denied",
                  "read_user_dir": "denied", "read_verifier": "ok"}
PROBE = os.path.join(HERE, "..", "src", "audit", "isolators", "probe.py")


def out(obj):
    print(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def check_plain(snap, verifiers):
    iso = PlainIsolator()
    cmd = [sys.executable, "-X", "utf8", "-B", PROBE, snap, verifiers]
    o1, _, rc1, _ = iso.run(cmd, readonly_dirs=[snap, verifiers])
    o2, _, rc2, _ = iso.run(cmd, readonly_dirs=[snap, verifiers])
    det = (rc1 == 0 and rc2 == 0 and o1 == o2)
    try:
        probe = json.loads(o1.decode("utf-8"))
    except Exception:  # noqa: BLE001
        probe = None
    ok = det and probe is not None and iso.info()["unsandboxed"] is True
    out({"isolator": "plain", "status": "pass" if ok else "fail",
         "unsandboxed": True, "deterministic": det, "probe": probe,
         "reason_code": "" if ok else "SELFTEST_FAILED"})
    return 0 if ok else 1


def check_docker(snap, verifiers):
    iso = DockerIsolator()
    if not iso.available():
        out({"isolator": "docker", "status": "untested", "reason_code": "UNAVAILABLE"})
        return 0
    pdir = os.path.dirname(PROBE)  # /ro/0=snap /ro/1=verifiers /ro/2=probe 所在目录
    cmd = ["python", "-X", "utf8", "-B", "/ro/2/probe.py", "/ro/0", "/ro/1"]
    try:
        o, _, rc, _ = iso.run(cmd, readonly_dirs=[snap, verifiers, pdir])
        probe = json.loads(o.decode("utf-8"))
    except Exception as ex:  # noqa: BLE001
        out({"isolator": "docker", "status": "fail", "reason_code": "TOOL_ERROR",
             "detail": str(ex)[:120]})
        return 1
    ok = rc == 0 and probe == SANDBOX_EXPECT
    out({"isolator": "docker", "status": "pass" if ok else "fail", "unsandboxed": False,
         "probe": probe, "reason_code": "" if ok else "ISOLATION_LEAK"})
    return 0 if ok else 1


def check_appcontainer(snap, verifiers):
    iso = AppContainerIsolator()
    if not iso.available():
        out({"isolator": "appcontainer", "status": "untested", "reason_code": "UNAVAILABLE"})
        return 0
    cmd = [sys.executable, "-X", "utf8", "-B", PROBE, snap, verifiers]
    # D-005e：AppContainer 默认无权读解释器与探针脚本，须一并授予只读
    # D-005i：授权上提到 versions\ 层（launcher 探测 current junction 需读父层）
    ro = [snap, verifiers, os.path.dirname(PROBE),
          os.path.dirname(os.path.dirname(sys.executable))]
    try:
        o, _, rc, _ = iso.run(cmd, readonly_dirs=ro)
        # D-005i：WorkBuddy python 启动器在沙箱内探测 real location 失败会打
        # 一行提示（fallback 后正常执行），取最后一行 {...} JSON（探针单行确定性）
        lines = [ln for ln in o.decode("utf-8").splitlines()
                 if ln.strip().startswith("{")]
        probe = json.loads(lines[-1]) if lines else None
    except Exception as ex:  # noqa: BLE001
        out({"isolator": "appcontainer", "status": "fail", "reason_code": "TOOL_ERROR",
             "detail": str(ex)[:120]})
        return 1
    ok = rc == 0 and probe == SANDBOX_EXPECT
    out({"isolator": "appcontainer", "status": "pass" if ok else "fail", "unsandboxed": False,
         "probe": probe, "reason_code": "" if ok else "ISOLATION_LEAK"})
    return 0 if ok else 1


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else "plain"
    snap = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.abspath(os.path.join(HERE, "..", "tests"))
    verifiers = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else os.path.abspath(
        os.path.join(HERE, "..", "src", "audit", "verifiers"))
    return {"plain": check_plain, "docker": check_docker,
            "appcontainer": check_appcontainer}[kind](snap, verifiers)


if __name__ == "__main__":
    sys.exit(main())
