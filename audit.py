#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit.py 安装器 CLI（纯标准库单入口）。

子命令：install | bootstrap | selftest | verify-result | rerun | run
输出：单行 JSON（sort_keys、UTF-8）；退出码 0=成功 1=失败 2=用法/未实现。
run（端到端）由 P7 交付，本文件留位。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

LOCK_NAME = "env.lock.json"


def out(obj, rc=0):
    print(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return rc


def _run(cmd, timeout=120):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_lock(root):
    with open(os.path.join(root, LOCK_NAME), encoding="utf-8") as f:
        return json.load(f)


def _ver_ge(version, minv):
    def key(s):
        parts = []
        for seg in re.split(r"[^\d.]+", s):
            for piece in seg.split("."):
                parts.append(int(piece) if piece.isdigit() else 0)
        while parts and parts[-1] == 0:
            parts.pop()
        return parts or [0]
    return key(version) >= key(minv)


def scan_tools(lock):
    """第 0 步扫描：needed 缺失 → fail；可选缺失 → manual_list；版本低于 min → fail。"""
    tools, missing, manual = {}, [], []
    for t in lock["tools"]:
        exe = shutil.which(t["name"])
        version, ver_ok = "", True
        if exe:
            detect = t.get("detect")
            if detect:
                rc, so = _run([exe] + detect, timeout=60)
                if rc == 0:
                    m = re.search(r"\d+(\.\d+)+", so)
                    version = m.group(0) if m else "detected"
                    if t.get("min") and not _ver_ge(version, t["min"]):
                        ver_ok = False
                else:
                    exe = None  # 探测命令失败（如 docker daemon 不在）
        found = exe is not None and ver_ok
        tools[t["name"]] = {"found": found, "needed": bool(t.get("needed")),
                            "path": exe or "", "version": version,
                            "min": t.get("min", "")}
        if not found:
            if t.get("needed"):
                missing.append(t["name"])
            else:
                manual.append(t["name"])
    return tools, missing, manual


def deploy(source, target):
    """拷 work.dirs + work.files 到 target，逐文件 sha256 与源对照。"""
    lock = load_lock(source)
    items = []
    for d in lock["work"]["dirs"]:
        src = os.path.join(source, d)
        for dp, _, fns in os.walk(src):
            for fn in fns:
                items.append(os.path.relpath(os.path.join(dp, fn), source).replace("\\", "/"))
    for f in lock["work"]["files"]:
        if os.path.isfile(os.path.join(source, f)):
            items.append(f)
    problems = []
    for rel in items:
        s_full = os.path.join(source, *rel.split("/"))
        t_full = os.path.join(target, *rel.split("/"))
        os.makedirs(os.path.dirname(t_full), exist_ok=True)
        shutil.copyfile(s_full, t_full)
        if sha256_file(s_full) != sha256_file(t_full):
            problems.append(rel)
    return items, problems


def cmd_install(args):
    lock = load_lock(args.source)
    tools, missing, manual = scan_tools(lock)
    if missing:
        return out({"status": "fail", "cmd": "install", "missing_required": missing,
                    "manual_list": manual}, 1)
    items, problems = deploy(args.source, args.target)
    if problems:
        return out({"status": "fail", "cmd": "install", "hash_problems": problems}, 1)
    return out({"status": "ok", "cmd": "install", "files": len(items),
                "manual_list": sorted(manual), "target": os.path.abspath(args.target)})


def cmd_bootstrap(args):
    rc_inst = cmd_install(args)
    if rc_inst != 0:
        return rc_inst
    src = os.path.join(os.path.abspath(args.target), "src")
    code = ("import sys; sys.path.insert(0, r'%s'); "
            "import audit.runtime, audit.dual, audit.store, audit.isolators; print('IMPORT_OK')" % src)
    rc, so = _run([sys.executable, "-X", "utf8", "-B", "-c", code])
    imports_ok = rc == 0 and "IMPORT_OK" in so
    if not imports_ok:
        return out({"status": "fail", "cmd": "bootstrap", "imports_ok": False,
                    "detail": so.strip()[:160]}, 1)
    rc2, so2 = _run([sys.executable, "-X", "utf8", "-B",
                     os.path.join(args.target, "tools", "selfcheck.py"), "plain"],
                    timeout=300)
    line = so2.strip().splitlines()[-1] if so2.strip() else "{}"
    selftest = json.loads(line)
    ok = rc2 == 0 and selftest.get("status") == "pass"
    return out({"status": "ok" if ok else "fail", "cmd": "bootstrap",
                "imports_ok": True, "selftest": selftest}, 0 if ok else 1)


def cmd_selftest(args):
    script = os.path.join(args.target, "tools", "selfcheck.py")
    rc, so = _run([sys.executable, "-X", "utf8", "-B", script, "plain"], timeout=300)
    line = so.strip().splitlines()[-1] if so.strip() else "{}"
    try:
        obj = json.loads(line)
    except ValueError:
        return out({"status": "fail", "cmd": "selftest", "detail": line[:160]}, 1)
    ok = rc == 0 and obj.get("status") == "pass"
    return out({"status": "ok" if ok else "fail", "cmd": "selftest",
                "result": obj}, 0 if ok else 1)


def cmd_verify_result(args):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
    from audit import dual  # noqa: E402
    bundle, compare = dual.aggregate(args.run_dir)
    sigs = [{k: v for k, v in s.items() if k != "sig"} for s in bundle["signatures"]]
    ok = bundle["dual_signed"]
    return out({"status": "ok" if ok else "fail", "cmd": "verify-result",
                "dual_signed": ok, "signatures": sigs, "compare": compare}, 0 if ok else 1)


def cmd_rerun(args):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
    from audit import dual  # noqa: E402
    data = []
    for p in args.compare:
        with open(p, encoding="utf-8") as f:
            data.append(json.load(f))
    va, vb = dual.verdicts_sha256(data[0]), dual.verdicts_sha256(data[1])
    equal = va == vb
    return out({"status": "ok" if equal else "fail", "cmd": "rerun",
                "equal": equal, "a": va, "b": vb}, 0 if equal else 1)


def cmd_run(args):  # P7 端到端：契约 + 快照 + 真实验证器 → 落盘
    work = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(work, "src"))
    from audit import runtime, store  # noqa: E402
    from audit.canonical import sha256_json  # noqa: E402
    import platform  # noqa: E402

    with open(args.contract, encoding="utf-8") as f:
        contract = json.load(f)
    contract_sha = sha256_json({k: v for k, v in contract.items() if k != "signing_anchor"})

    vdir = os.path.join(work, "src", "audit", "verifiers")
    vh = {}
    for fn in sorted(os.listdir(vdir)):
        if fn.endswith(".py") and fn not in ("__init__.py", "common.py"):
            vh[fn] = sha256_file(os.path.join(vdir, fn))

    def runner(clause, snapshot):
        vf = os.path.join(vdir, clause.lower().replace("-", "") + ".py")
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", vf, snapshot],
                            capture_output=True, timeout=300)
        if r.returncode != 0:
            raise RuntimeError("verifier exit %d" % r.returncode)
        return json.loads(r.stdout.decode("utf-8"))

    env = {"os": platform.platform()[:60], "python": platform.python_version(),
           "admin": False, "notes": "audit.py run"}
    os.makedirs(args.key_dir, exist_ok=True)
    result, keys = runtime.run(args.snapshot, contract, contract_sha, runner,
                               verifier_hashes=vh, environment=env, key_dir=args.key_dir)
    d = store.store_result(result, keys, args.out, args.host)
    return out({"status": "ok", "cmd": "run", "result_dir": d,
                "contract_id": contract["contract_id"], "run_id": store.run_id(result),
                "rollup": result["rollup"], "summary": result["summary"]})


def main():
    ap = argparse.ArgumentParser(prog="audit.py", description="审计安装器 CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("install", help="扫描 + 部署 + 哈希校验")
    p.add_argument("--source", default=".")
    p.add_argument("--target", required=True)
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("bootstrap", help="install + 结构自检")
    p.add_argument("--source", default=".")
    p.add_argument("--target", required=True)
    p.set_defaults(func=cmd_bootstrap)

    p = sub.add_parser("selftest", help="四探针 + plain 确定性")
    p.add_argument("--target", default=".")
    p.set_defaults(func=cmd_selftest)

    p = sub.add_parser("verify-result", help="验签 + 双签汇总复核")
    p.add_argument("--run-dir", required=True)
    p.set_defaults(func=cmd_verify_result)

    p = sub.add_parser("rerun", help="两份 result.json 比对")
    p.add_argument("--compare", nargs=2, required=True, metavar=("RESULT_A", "RESULT_B"))
    p.set_defaults(func=cmd_rerun)

    p = sub.add_parser("run", help="端到端审计")
    p.add_argument("--contract", required=True)
    p.add_argument("--snapshot", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--key-dir", required=True)
    p.add_argument("--host", default="host-a")
    p.set_defaults(func=cmd_run)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
