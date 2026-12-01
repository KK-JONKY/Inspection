# -*- coding: utf-8 -*-
"""GIT 上传适配器：bundle 落盘 + 工地仓库化 + push 私有远端。

接线（2026-12-01，DESIGN-双签端到端.md 步骤 7 / README 口径 5）：
  1) dual.aggregate 落盘 bundle.json + compare.json（补齐 bundle 布局）；
  2) 工地 git init（分支默认 audit-results）+ 仓库级身份默认 + .gitignore
     （永不推：e2e/keys/ 私钥、e2e/golden/ 原始快照、logs/ 本地日志、
      push-receipt.json 本地回执、__pycache__）；
  3) add + commit + push -u origin <branch>；
  4) 回执写 <bundle_dir>/push-receipt.json（本地留痕，不入库）。
remote 未传 → disabled，绝不联网（冻结语义不变）。
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

RECEIPT_SCHEMA = "push-receipt/v1"
IGNORE = {"e2e/keys/", "e2e/golden/", "logs/", "push-receipt.json", "__pycache__/"}


def _receipt(bundle_dir, **kw):
    base = {"schema": RECEIPT_SCHEMA, "enabled": True,
            "bundle_dir": os.path.basename(os.path.normpath(bundle_dir)),
            "pushed_at": datetime.now(timezone.utc).isoformat()}
    base.update(kw)
    return base


def _git(work, *args):
    """git 子进程：GIT_TERMINAL_PROMPT=0 防交互挂起；返回 CompletedProcess。"""
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(["git", "-C", work, *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=300)


def _json_write(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True,
                  separators=(",", ":"))
        f.write("\n")


def push(bundle_dir, remote=None, branch="audit-results", work=None):
    """推 bundle 到私有远端；remote 未传 → disabled，绝不联网。"""
    bundle_dir = os.path.abspath(bundle_dir)
    if not remote:
        return {"schema": RECEIPT_SCHEMA, "enabled": False, "pushed": False,
                "bundle_dir": os.path.basename(bundle_dir), "remote": "",
                "reason_code": "NO_REMOTE_CONFIGURED"}

    # 1) bundle 落盘（aggregate：验签 + 四项比对 → bundle.json / compare.json）
    work = os.path.abspath(work or os.path.join(bundle_dir, "..", "..", "..", ".."))
    sys.path.insert(0, os.path.join(work, "src"))
    from audit import dual  # noqa: E402
    from audit.canonical import sha256_json  # noqa: E402
    b, c = dual.aggregate(bundle_dir)
    _json_write(os.path.join(bundle_dir, "bundle.json"), b)
    _json_write(os.path.join(bundle_dir, "compare.json"), c)

    # 2) 仓库化：init + 身份默认 + .gitignore（幂等）
    if not os.path.isdir(os.path.join(work, ".git")):
        r = _git(work, "init", "-b", branch)
        if r.returncode != 0:
            return _receipt(bundle_dir, remote=remote, branch=branch, pushed=False,
                            reason_code="GIT_INIT_FAILED", detail=r.stderr[-400:])
    r = _git(work, "config", "user.email")
    if r.returncode != 0 or not r.stdout.strip():
        _git(work, "config", "user.name", "audit-pusher")
        _git(work, "config", "user.email", "audit-pusher@users.noreply.github.com")
    gi = os.path.join(work, ".gitignore")
    lines = set()
    if os.path.isfile(gi):
        with open(gi, encoding="utf-8") as f:
            lines = {ln.strip() for ln in f if ln.strip()}
    if lines != IGNORE | lines:
        with open(gi, "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(IGNORE | lines)) + "\n")

    # 3) commit + push
    _git(work, "add", "-A")
    if _git(work, "status", "--porcelain").stdout.strip():
        msg = "audit: %s run %s dual_signed=%s" % (
            b.get("contract_id", "?"), b.get("run_id", "?"), b.get("dual_signed"))
        r = _git(work, "commit", "-m", msg)
        if r.returncode != 0:
            return _receipt(bundle_dir, remote=remote, branch=branch, pushed=False,
                            reason_code="GIT_COMMIT_FAILED", detail=r.stderr[-400:])
    if _git(work, "remote", "get-url", "origin").returncode == 0:
        _git(work, "remote", "set-url", "origin", remote)
    else:
        _git(work, "remote", "add", "origin", remote)
    p = _git(work, "push", "-u", "origin", branch)
    commit = _git(work, "rev-parse", "HEAD").stdout.strip()

    # 4) 回执（本地留痕，.gitignore 排除不入库）
    receipt = _receipt(
        bundle_dir, remote=remote, branch=branch,
        pushed=p.returncode == 0,
        reason_code="OK" if p.returncode == 0 else "PUSH_FAILED",
        detail="" if p.returncode == 0 else (p.stderr or "")[-400:],
        commit=commit, bundle_sha256=sha256_json(b),
        dual_signed=bool(b.get("dual_signed")))
    _json_write(os.path.join(bundle_dir, "push-receipt.json"), receipt)
    return receipt
