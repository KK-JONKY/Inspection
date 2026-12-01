# -*- coding: utf-8 -*-
"""AppContainer 隔离器诊断：裸调 run() 打印 rc/stdout/stderr，定位 D-005 剩余层。

用法：python tools/diag_ac.py
  1) min   —— 最小命令（解释器自检 print），验证 EXE/DLL 映射是否通
  2) probe —— 完整四探针，验证隔离期望
"""
import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(WORK, "src"))

from audit.isolators.appcontainer import AppContainerIsolator  # noqa: E402

PROBE = os.path.join(WORK, "src", "audit", "isolators", "probe.py")


def run_one(iso, cmd, ro, label):
    o, e, rc, _ = iso.run(cmd, readonly_dirs=ro)
    print("[%s] rc=%s (0x%X) stdout=%r stderr=%r" % (label, rc, rc, o[:400], e[:200]))
    return rc, o


def main():
    iso = AppContainerIsolator()
    print("available:", iso.available())
    sid = iso._sid or iso.available() and iso._sid
    if sid and sid.value:
        from audit.isolators import appcontainer as ac
        s = ctypes.c_wchar_p()
        ac.advapi32.ConvertSidToStringSidW(sid, ctypes.byref(s))
        print("profile SID:", s.value)
    # 0) System32 最小依赖命令：ALL APPLICATION PACKAGES 默认有权限，不依赖我们的授权
    #    能跑 → 机制通，问题在 python 目录授权；也挂 → 机制级问题
    run_one(iso, [r"C:\Windows\System32\hostname.exe"], [], "sys32")
    ro = [os.path.join(WORK, "tests"),
          os.path.join(WORK, "src", "audit", "verifiers"),
          os.path.dirname(PROBE),
          os.path.dirname(os.path.dirname(sys.executable))]  # D-005i：含 launcher 的 versions 层
    rc, _ = run_one(iso, [sys.executable, "-X", "utf8", "-B", "-c", "print('AC-OK')"], ro, "min")
    if rc == 0:
        run_one(iso, [sys.executable, "-X", "utf8", "-B", PROBE,
                      os.path.join(WORK, "tests"),
                      os.path.join(WORK, "src", "audit", "verifiers")], ro, "probe")
    print("DIAG DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
