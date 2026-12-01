# -*- coding: utf-8 -*-
"""Codex 编排器层：经 codex exec 盲跑验证器。

口径（docs/HOSTB-宿主B接入与Codex编排.md §2，实测冻结）：
模型不签名、不填表、不落盘；prompt 盲跑（只给命令不给期望答案）；
codex 出站须显式走系统代理（reqwest 只认环境变量代理）；输出经 -o 文件回收，运行时收口。
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.abspath(os.path.join(HERE, "..", ".."))
VD = os.path.join(WORK, "src", "audit", "verifiers")
MODEL = "gpt-6.2-astra"
TIMEOUT = 600


def discover_codex():
    """codex.exe 位置：CODEX_CLI_PATH 环境变量 → PATH → ~/.codex/config.toml 的
    CODEX_CLI_PATH → WindowsApps glob（WindowsApps 目录枚举受限，glob 常空，仅兜底）。"""
    env = os.environ.get("CODEX_CLI_PATH")
    if env and os.path.isfile(env):
        return env
    from shutil import which
    w = which("codex")
    if w:
        return w
    import re
    cfg = os.path.join(os.path.expanduser("~"), ".codex", "config.toml")
    try:
        with open(cfg, encoding="utf-8") as f:
            m = re.search(r"CODEX_CLI_PATH\s*=\s*['\"]([^'\"]+)['\"]", f.read())
        if m and os.path.isfile(m.group(1)):
            return m.group(1)
    except OSError:
        pass
    hits = sorted(glob.glob(os.path.join(
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        "WindowsApps", "OpenAI.Codex_*", "app", "resources", "codex.exe")))
    if not hits:
        raise RuntimeError("codex.exe 未找到：CODEX_CLI_PATH / PATH / config.toml / WindowsApps glob 均无")
    return hits[-1]


def discover_proxy():
    """系统代理（HKCU 注册表）→ http://host:port；无则 None。"""
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
        enable, _ = winreg.QueryValueEx(k, "ProxyEnable")
        server, _ = winreg.QueryValueEx(k, "ProxyServer")
        if enable and server:
            return "http://" + server
    except OSError:
        pass
    return None


def run_codex(work, prompt, timeout=TIMEOUT):
    """一次 codex exec 盲跑；返回最终回复文本（-o 文件，UTF-8，strip）。"""
    codex = discover_codex()
    env = dict(os.environ)
    proxy = discover_proxy()
    if proxy:
        env["HTTP_PROXY"] = env["HTTPS_PROXY"] = proxy
        env.pop("ALL_PROXY", None)
        env["NO_PROXY"] = ""
    fd, last = tempfile.mkstemp(prefix="codex-last-", suffix=".txt")
    os.close(fd)
    argv = [codex, "exec", "--ignore-user-config", "--ignore-rules",
            "--sandbox", "danger-full-access", "-C", work,
            "--skip-git-repo-check", "--ephemeral",
            "-c", 'model="%s"' % MODEL, "-o", last, prompt]
    try:
        # stdin=DEVNULL：非 TTY 下 codex exec 会读 stdin 至 EOF 才继续，
        # 继承管道永不 EOF → 无限等待（smoke 实测根因）
        subprocess.run(argv, env=env, capture_output=True, timeout=timeout,
                       stdin=subprocess.DEVNULL)
        with open(last, encoding="utf-8") as f:
            return f.read().strip()
    finally:
        try:
            os.remove(last)
        except OSError:
            pass


def make_runner(work=WORK):
    """产出 runner(clause, snapshot)：经 codex 盲跑对验证器，返回其 stdout JSON。"""
    def runner(clause, snapshot):
        vf = os.path.join(VD, clause.lower().replace("-", "") + ".py")
        cmd = '"%s" -X utf8 -B "%s" "%s"' % (sys.executable, vf, os.path.abspath(snapshot))
        prompt = ("运行下面这条命令，然后把命令的 stdout 原样作为你的最终回复完整返回，"
                  "不要任何解释、代码块标记或其他文字：\n" + cmd)
        return json.loads(run_codex(work, prompt))
    return runner


def run_host(contract_path, snapshot, out_root, key_dir, host="host-b", work=WORK):
    """一次完整 Codex 编排审计并落盘（默认 host-b）。"""
    sys.path.insert(0, os.path.join(work, "src"))
    from audit import runtime, store
    from audit.canonical import sha256_file, sha256_json
    import platform
    with open(contract_path, encoding="utf-8") as f:
        contract = json.load(f)
    contract_sha = sha256_json({k: v for k, v in contract.items() if k != "signing_anchor"})
    vh = {fn: sha256_file(os.path.join(VD, fn))
          for fn in sorted(os.listdir(VD))
          if fn.endswith(".py") and fn not in ("__init__.py", "common.py")}
    env = {"os": platform.platform()[:60], "python": platform.python_version(),
           "admin": False, "notes": "codex exec orchestration"}
    os.makedirs(key_dir, exist_ok=True)
    result, keys = runtime.run(snapshot, contract, contract_sha, make_runner(work),
                               verifier_hashes=vh, environment=env, key_dir=key_dir)
    d = store.store_result(result, keys, out_root, host)
    return result, d


def main():
    ap = argparse.ArgumentParser(prog="codex_layer.py", description="Codex 编排审计（host-b）")
    ap.add_argument("--contract", required=True)
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--key-dir", required=True)
    ap.add_argument("--host", default="host-b")
    args = ap.parse_args()
    result, d = run_host(args.contract, args.snapshot, args.out, args.key_dir, args.host)
    print(json.dumps({"status": "ok", "host": args.host, "result_dir": d,
                      "contract_id": result["contract"]["id"],
                      "rollup": result["rollup"], "summary": result["summary"]},
                     ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
