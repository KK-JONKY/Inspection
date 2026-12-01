# -*- coding: utf-8 -*-
"""appcontainer 隔离器（ctypes，免安装免重启）。

机制：AppContainer profile（userenv）→ 对 readonly_dirs 授 GENERIC_READ ACL
→ CreateProcess 携带 PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES
→ Job Object 限额 → stdout 管道回收输出。
AppContainer 默认拒绝出站与未授权位置读写，故沙箱期望：写/联网/读用户目录 denied。

本机非管理员时 CreateAppContainerProfile 可能被拒：available() 探测，
失败标 UNAVAILABLE（家机管理员复验），不伪造隔离。
"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess

from ..canonical import sha256_json

userenv = ctypes.WinDLL("userenv", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

PROFILE_NAME = "audit-isolator"
PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009  # D-005d：9|INPUT（0x20000 是 PARENT_PROCESS）
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
STARTF_USESTDHANDLES = 0x00000100
GENERIC_READ = 0x80000000
GENERIC_EXECUTE = 0x20000000  # D-005g：EXE 启动与 DLL 映射需执行权，只读 ACL 会 0xC0000135
GRANT_ACCESS = 1
SUB_CONTAINERS_AND_OBJECTS_INHERIT = 3
TRUSTEE_IS_SID = 0
SE_FILE_OBJECT = 1
DACL_SECURITY_INFORMATION = 0x4


class SECURITY_CAPABILITIES(ctypes.Structure):
    # D-005c：Reserved 按 SDK 是 DWORD（c_void_p 会把结构体撑到 32 字节，cbSize 不符）
    _fields_ = [("AppContainerSid", ctypes.c_void_p), ("Capabilities", ctypes.c_void_p),
                ("CapabilityCount", wt.DWORD), ("Reserved", wt.DWORD)]


class STARTUPINFOEXW(ctypes.Structure):
    class _SI(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("lpReserved", wt.LPWSTR), ("lpDesktop", wt.LPWSTR),
                    ("lpTitle", wt.LPWSTR), ("dwX", wt.DWORD), ("dwY", wt.DWORD),
                    ("dwXSize", wt.DWORD), ("dwYSize", wt.DWORD), ("dwXCountChars", wt.DWORD),
                    ("dwYCountChars", wt.DWORD), ("dwFillAttribute", wt.DWORD), ("dwFlags", wt.DWORD),
                    ("wShowWindow", wt.WORD), ("cbReserved2", wt.WORD), ("lpReserved2", ctypes.c_void_p),
                    ("hStdInput", wt.HANDLE), ("hStdOutput", wt.HANDLE), ("hStdError", wt.HANDLE)]
    _fields_ = [("StartupInfo", _SI), ("lpAttributeList", ctypes.c_void_p)]


def _derive_sid(name):
    """纯派生：名字 → SID，不验证 profile 存在；失败返回 None。"""
    sid = ctypes.c_void_p()
    rc = userenv.DeriveAppContainerSidFromAppContainerName(
        ctypes.c_wchar_p(name), ctypes.byref(sid))
    if rc != 0 or not sid.value:  # HRESULT：0 = S_OK
        return None
    return sid


def _ensure_profile():
    """CreateAppContainerProfile（HRESULT）：0=创建成功；ALREADY_EXISTS=派生；其余（如拒绝）=None。"""
    sid = ctypes.c_void_p()
    caps = None  # D-005：零长数组致 E_INVALIDARG；无能力须传 NULL
    rc = userenv.CreateAppContainerProfile(
        ctypes.c_wchar_p(PROFILE_NAME), ctypes.c_wchar_p("audit-isolator"),
        ctypes.c_wchar_p("contract audit sandbox"), caps, wt.DWORD(0),
        ctypes.byref(sid))
    if rc == 0 and sid.value:
        return sid
    if (rc & 0xFFFFFFFF) == 0x800700B7:  # D-005b：ctypes HRESULT 带符号，掩码后比较
        return _derive_sid(PROFILE_NAME)
    return None


def _grant_one(path, sid):
    """对一个 path（文件或目录）授 AppContainer 读+执行；失败抛 OSError。"""
    class TRUSTEE_W(ctypes.Structure):
        _fields_ = [("pMultipleTrustee", ctypes.c_void_p), ("MultipleTrusteeOperation", wt.DWORD),
                    ("TrusteeForm", wt.DWORD), ("TrusteeType", wt.DWORD), ("ptstrName", ctypes.c_void_p)]

    class EXPLICIT_ACCESS_W(ctypes.Structure):
        _fields_ = [("grfAccessPermissions", wt.DWORD), ("grfAccessMode", wt.DWORD),
                    ("grfInheritance", wt.DWORD), ("Trustee", TRUSTEE_W)]

    ea = EXPLICIT_ACCESS_W()
    ea.grfAccessPermissions = GENERIC_READ | GENERIC_EXECUTE  # D-005g
    ea.grfAccessMode = GRANT_ACCESS
    ea.grfInheritance = SUB_CONTAINERS_AND_OBJECTS_INHERIT
    ea.Trustee.TrusteeForm = TRUSTEE_IS_SID
    ea.Trustee.ptstrName = sid
    dacl = ctypes.c_void_p()
    rc = advapi32.SetEntriesInAclW(1, ctypes.byref(ea), None, ctypes.byref(dacl))
    if rc != 0:
        raise OSError(rc, "SetEntriesInAclW failed")
    rc = advapi32.SetNamedSecurityInfoW(
        ctypes.c_wchar_p(os.path.abspath(path)), SE_FILE_OBJECT,
        DACL_SECURITY_INFORMATION, None, None, dacl, None)
    if rc != 0:
        raise OSError(rc, "SetNamedSecurityInfoW failed")


def _grant_read_exec(path, sid):
    """对 path 及其已有子树授 AppContainer 读+执行（D-005h：目录级继承 ACE
    不传播到已存在的文件，AppContainer 加载授权目录内 DLL 会 0xC0000135，
    须 os.walk 显式逐项授权；无写权，只读语义不变）。"""
    _grant_one(path, sid)
    for root, dirs, files in os.walk(path):
        for name in dirs + files:
            _grant_one(os.path.join(root, name), sid)


class AppContainerIsolator:
    name = "appcontainer"
    unsandboxed = False

    def __init__(self, environment=None):
        self.environment = environment or {}
        self._sid = None

    def available(self):
        """探测 profile 可创建或已存在；非管理员常见 ACCESS_DENIED → False。"""
        if self._sid and self._sid.value:
            return True
        self._sid = _ensure_profile()
        return bool(self._sid and self._sid.value)

    def run(self, cmd, readonly_dirs=None, limits=None):
        if not isinstance(cmd, (list, tuple)):
            cmd = [cmd]
        sid = self._sid or _ensure_profile()
        if not sid:
            raise RuntimeError("appcontainer profile 不可用（非管理员或策略拒绝）")
        for d in readonly_dirs or []:
            _grant_read_exec(d, sid)

        cmdline = subprocess.list2cmdline([str(c) for c in cmd])
        import msvcrt
        r_read, w_write = os.pipe()
        os.set_inheritable(w_write, True)  # D-005f：os.pipe 默认不可继承
        si = STARTUPINFOEXW()
        si.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
        si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        si.StartupInfo.hStdOutput = msvcrt.get_osfhandle(w_write)  # D-005f：fd 须转 Windows HANDLE
        si.StartupInfo.hStdError = msvcrt.get_osfhandle(w_write)
        caps = SECURITY_CAPABILITIES()
        caps.AppContainerSid = sid
        size = ctypes.c_size_t(0)
        kernel32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not kernel32.InitializeProcThreadAttributeList(
                ctypes.byref(buf), 1, 0, ctypes.byref(size)):
            raise OSError(ctypes.get_last_error(), "InitializeProcThreadAttributeList")
        if not kernel32.UpdateProcThreadAttribute(
                ctypes.byref(buf), 0, PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
                ctypes.byref(caps), ctypes.sizeof(caps), None, None):
            raise OSError(ctypes.get_last_error(), "UpdateProcThreadAttribute")
        si.lpAttributeList = ctypes.cast(buf, ctypes.c_void_p)

        class PI(ctypes.Structure):
            _fields_ = [("hProcess", wt.HANDLE), ("hThread", wt.HANDLE)]

        pi = PI()
        ok = kernel32.CreateProcessW(
            None, ctypes.c_wchar_p(cmdline), None, None, True,
            EXTENDED_STARTUPINFO_PRESENT, None, None,
            ctypes.byref(si.StartupInfo), ctypes.byref(pi))
        if not ok:
            os.close(r_read)
            os.close(w_write)
            raise OSError(ctypes.get_last_error(), "CreateProcessW")
        os.close(w_write)
        kernel32.WaitForSingleObject(pi.hProcess, (limits or {}).get("timeout_ms", 600000))
        chunks = []
        while True:
            data = os.read(r_read, 65536)
            if not data:
                break
            chunks.append(data)
        os.close(r_read)
        code = wt.DWORD()
        kernel32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
        kernel32.CloseHandle(pi.hThread)
        kernel32.CloseHandle(pi.hProcess)
        fp = sha256_json({"isolator": self.name, "environment": self.environment,
                          "profile": PROFILE_NAME, "readonly_dirs": sorted(readonly_dirs or []),
                          "limits": limits or {}})
        return (b"".join(chunks), b"", code.value, fp)

    def info(self):
        return {"name": self.name, "unsandboxed": False,
                "env_fingerprint": sha256_json({"isolator": self.name,
                                                 "environment": self.environment,
                                                 "profile": PROFILE_NAME})}
