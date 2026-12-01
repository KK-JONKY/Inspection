# -*- coding: utf-8 -*-
"""ed25519 签名：Git 自带 ssh-keygen -Y sign / verify（SSHSIG）。"""
import os
import shutil
import subprocess
import tempfile

NAMESPACE = "contract-audit-v3"
IDENTITY = "audit"


def ssh_keygen():
    exe = shutil.which("ssh-keygen")
    if exe:
        return exe
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        cand = os.path.join(base, "Git", "usr", "bin", "ssh-keygen.exe")
        if os.path.isfile(cand):
            return cand
    raise RuntimeError("找不到 ssh-keygen")


def generate_key(key_dir=None):
    """生成临时 ed25519 密钥对；返回 (private_path, public_path)。无口令，不落工程目录。"""
    d = key_dir or tempfile.mkdtemp(prefix="audit-key-")
    priv = os.path.join(d, "ed25519")
    if not os.path.exists(priv):
        subprocess.run([ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-f", priv], check=True)
    return priv, priv + ".pub"


def sign(payload_bytes, private_path):
    """对 UTF-8 字节签名，返回 SSHSIG 文本（不含文件名）。"""
    if isinstance(payload_bytes, str):
        payload_bytes = payload_bytes.encode("utf-8")
    d = tempfile.mkdtemp(prefix="audit-sign-")
    msg = os.path.join(d, "payload")
    with open(msg, "wb") as f:
        f.write(payload_bytes)
    subprocess.run([ssh_keygen(), "-Y", "sign", "-q", "-f", private_path, "-n", NAMESPACE, msg], check=True)
    with open(msg + ".sig", encoding="ascii") as f:
        return f.read().strip()


def verify(payload_bytes, sig_text, public_path):
    """验签成功返回 True；失败（含错误签名）返回 False，不抛异常。"""
    if isinstance(payload_bytes, str):
        payload_bytes = payload_bytes.encode("utf-8")
    d = tempfile.mkdtemp(prefix="audit-verify-")
    msg, sigf = os.path.join(d, "payload"), os.path.join(d, "payload.sig")
    allowed = os.path.join(d, "allowed_signers")
    with open(msg, "wb") as f:
        f.write(payload_bytes)
    with open(sigf, "w", encoding="ascii") as f:
        f.write(sig_text.strip() + "\n")
    with open(public_path, encoding="ascii") as f:
        pub = f.read().strip()
    with open(allowed, "w", encoding="ascii") as f:
        f.write(f"{IDENTITY} {pub}\n")
    with open(msg, "rb") as stdin:
        r = subprocess.run([ssh_keygen(), "-Y", "verify", "-q", "-f", allowed, "-I", IDENTITY,
                            "-n", NAMESPACE, "-s", sigf], stdin=stdin, capture_output=True)
    return r.returncode == 0
