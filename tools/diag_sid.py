# -*- coding: utf-8 -*-
"""SID 实证：Derive 派生 / 注册表 profile SID / Create 返回值 三方对照。

用法：python tools/diag_sid.py
"""
import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

userenv = ctypes.WinDLL("userenv", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)


def sidstr(p):
    s = ctypes.c_wchar_p()
    if not advapi32.ConvertSidToStringSidW(p, ctypes.byref(s)):
        return "<convert-fail>"
    return s.value


def main():
    # 1) Derive 独立调用
    sid1 = ctypes.c_void_p()
    rc1 = userenv.DeriveAppContainerSidFromAppContainerName(
        ctypes.c_wchar_p("audit-isolator"), ctypes.byref(sid1))
    print("derive rc=%s sid=%s" % (rc1, sidstr(sid1) if rc1 == 0 else "-"))

    # 2) 注册表里 profile 的权威 SID
    import winreg
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Local Settings"
                           r"\Software\Microsoft\Windows\CurrentVersion"
                           r"\AppContainer\Storage\audit-isolator")
        print("reg SID:", winreg.QueryValueEx(k, "SID")[0])
    except OSError as e:
        print("reg SID: <读取失败> %r" % e)

    # 3) 隔离器运行时 SID（available 路径）
    from audit.isolators.appcontainer import AppContainerIsolator
    iso = AppContainerIsolator()
    iso.available()
    print("runtime SID:", sidstr(iso._sid))
    return 0


if __name__ == "__main__":
    sys.exit(main())
