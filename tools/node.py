# -*- coding: utf-8 -*-
"""施工日志 + 里程碑门（零依赖）。明日施工的"进度记录仪"，用户回来后看 status 即知进度。

由本工具强制的规则：
  1. 里程碑按 P1→P7 顺序放行：start Pn 要求 P(n-1) 已有 accept 通过记录（--override "理由" 可跳过，但会记入日志）。
  2. accept = 验收复现：验收命令连续跑两次，退出码都为 0 且两次 stdout 字节相同才算通过。
     验收前先做"文档-代码对齐检查"（按内容哈希，不按时间）：src/ 与 tests/ 下每个代码文件的当前内容
     必须是某条 change 记录登记过的（从未登记、或登记后又改过 → 拒绝验收）；生成物可用 <work>/.alignignore 排除。
  3. change：一条变更 = 代码文件与文档文件同一条记录（各记 sha256）。只改代码不改文档 → 拒绝，
     除非 --docs-unchanged "理由" 写明为何文档无需改。
  4. 验收出问题：defect 记症状 → 按文档回归追溯找根因 → fix 记根因与改动文件 → 从头复跑验收。

用法（--work 缺省 H:\\audit\\work；日志 <work>\\logs\\construction.log；路径均相对 --work）：
  python node.py start  P1 "契约与 schema v3"
  python node.py change "新增 profile 字段" --code src/audit/schema.py --doc docs/P1-契约与schema.md
  python node.py accept P1 --cmd "python tests/accept_P1.py" --cwd C:\\audit\\work
  python node.py done   P1 "13 项检查通过"
  python node.py defect D-001 "验收第 3 项失败：..."
  python node.py fix    D-001 "根因：...（追溯：验收标准 → 文档 §2 → 代码 x.py）" --files src/x.py docs/P1.md
  python node.py note   "假设：家里机器系统未知，适配器自动探测"
  python node.py status
事件以 JSONL 追加；status 打印人读进度表。
"""
import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import subprocess
import sys

MILESTONES = ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]
CODE_DIRS = ("src", "tests")
SKIP_DIRS = {"__pycache__", ".git"}
DEFAULT_WORK = os.environ.get("AUDIT_WORK") or "H:\\audit\\work"


def now_iso():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def to_posix(p):
    return p.replace("\\", "/")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def die(msg, code=2):
    print("拒绝：" + msg, file=sys.stderr)
    sys.exit(code)


class Log:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def events(self):
        out = []
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            out.append(json.loads(line))
                        except Exception:  # noqa: BLE001
                            pass
        return out

    def emit(self, ev):
        ev = {"ts": now_iso(), **ev}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        head = f"[{ev['ts']}] {ev['ev']} {ev.get('node') or ev.get('id') or ''}".rstrip()
        print(head + (f" — {ev['text']}" if ev.get("text") else ""))
        return ev


def state_of(events):
    st = {m: {"started": None, "accepted": None, "pass": None, "failed": None} for m in MILESTONES}
    for e in events:
        n = e.get("node")
        if n not in st:
            continue
        if e["ev"] == "start" and st[n]["started"] is None:
            st[n]["started"] = e["ts"]
        elif e["ev"] == "accept":
            st[n]["accepted"], st[n]["pass"] = e["ts"], bool(e.get("pass"))
        elif e["ev"] == "fail" and st[n]["failed"] is None:
            st[n]["failed"] = e["ts"]
    return st


def current_node(events):
    for e in reversed(events):
        if e["ev"] == "start":
            return e.get("node")
    return None


def alignment_problems(events, work, node):
    """文档-代码对齐检查（按内容，不按时间）：src/ 与 tests/ 下每个代码文件的当前 sha256，
    必须等于某条 change 记录里登记的 sha256（该记录同时含文档或写明 --docs-unchanged 理由）。
    从未登记、或登记后又改过 → 未对齐。可用 <work>/.alignignore（fnmatch 模式，每行一个）排除生成物。"""
    if not [e for e in events if e["ev"] == "start" and e.get("node") == node]:
        return ["尚未 start " + node]
    registered = {}
    for e in events:
        if e["ev"] == "change":
            for c in e.get("code", []):
                registered[c["path"]] = c["sha256"]
    pats = []
    ign = os.path.join(work, ".alignignore")
    if os.path.isfile(ign):
        with open(ign, encoding="utf-8") as f:
            pats = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    problems = []
    for d in CODE_DIRS:
        root = os.path.join(work, d)
        if not os.path.isdir(root):
            continue
        for dp, dn, fn in os.walk(root):
            dn[:] = [x for x in dn if x not in SKIP_DIRS]
            for f in fn:
                rel = to_posix(os.path.relpath(os.path.join(dp, f), work))
                if any(fnmatch.fnmatch(rel, p) for p in pats):
                    continue
                if registered.get(rel) != sha256_file(os.path.join(dp, f)):
                    problems.append(rel + ("" if rel in registered else "（从未登记）"))
    return problems


def cmd_start(a, log, ev):
    node = a.node
    if node in MILESTONES:
        i = MILESTONES.index(node)
        if i > 0:
            prev = MILESTONES[i - 1]
            if not state_of(ev)[prev]["pass"]:
                if not a.override:
                    die(f"{prev} 尚未验收通过。先 node.py accept {prev} 通过，再 start {node}。\n"
                        f"确需跳过请加 --override \"理由\"（会记入日志）。")
                log.emit({"ev": "note", "node": node, "text": f"OVERRIDE：跳过 {prev} 验收门。理由：{a.override}"})
    log.emit({"ev": "start", "node": node, "text": a.text, "cwd": os.getcwd()})


def cmd_simple(ev_name):
    def run(a, log, ev):
        log.emit({"ev": ev_name, "node": getattr(a, "node", None), "id": getattr(a, "id", None), "text": a.text})
    return run


def cmd_change(a, log, ev):
    if a.code and not a.doc and not a.docs_unchanged:
        die("只改代码不改文档：请同时给 --doc <文档>，或用 --docs-unchanged \"理由\" 说明文档为何无需改。")

    def entry(p):
        full = os.path.join(a.work, *to_posix(p).split("/"))
        if not os.path.isfile(full):
            die(f"文件不存在：{p}（相对 --work）")
        return {"path": to_posix(p), "sha256": sha256_file(full)}

    log.emit({"ev": "change", "node": current_node(ev), "text": a.text,
              "code": [entry(p) for p in a.code], "doc": [entry(p) for p in a.doc],
              "docs_unchanged": a.docs_unchanged})


def cmd_accept(a, log, ev):
    node = a.node
    if node not in MILESTONES:
        die("accept 只用于里程碑：" + "/".join(MILESTONES))
    if not a.cmd:
        die('accept 需要 --cmd "验收命令"')
    problems = alignment_problems(ev, a.work, node)
    if problems and not a.override:
        die("文档-代码未对齐：以下代码文件在本阶段被改动，但没有成对的 change 记录：\n  "
            + "\n  ".join(problems) + "\n先补 change（代码 + 文档同一条），再验收。")
    cwd = a.cwd or a.work
    os.makedirs(cwd, exist_ok=True)
    acc_dir = os.path.join(os.path.dirname(os.path.abspath(log.path)), "acceptance")  # 证据放在日志旁
    os.makedirs(acc_dir, exist_ok=True)
    runs, evidence = [], []
    tag = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    for i in (1, 2):
        r = subprocess.run(a.cmd, shell=True, cwd=cwd, capture_output=True)
        out = os.path.join(acc_dir, f"{node}-{tag}-run{i}.log")
        with open(out, "wb") as f:
            f.write(r.stdout + (b"\n--- stderr ---\n" + r.stderr if r.stderr else b""))
        evidence.append(out)
        runs.append((r.returncode, r.stdout))
    same = runs[0][1].rstrip() == runs[1][1].rstrip()
    passed = same and all(rc == 0 for rc, _ in runs)
    e = log.emit({"ev": "accept", "node": node, "pass": passed, "cmd": a.cmd, "cwd": cwd,
                  "rc": [rc for rc, _ in runs],
                  "stdout_sha256": [hashlib.sha256(o).hexdigest() for _, o in runs],
                  "reproduced": same, "uncovered": problems, "evidence": evidence})
    print(f"验收 {node}：{'通过（两次复现一致）' if passed else '未通过'}；rc={e['rc']} 复现={same}；证据 {evidence}")
    sys.exit(0 if passed else 1)


def cmd_fix(a, log, ev):
    log.emit({"ev": "fix", "id": a.id, "node": current_node(ev), "text": a.text, "files": a.files or []})


def cmd_status(a, log, ev):
    st = state_of(ev)
    print(f"施工进度（日志 {log.path}）")
    print(f"{'里程碑':<6} {'状态':<8} {'开始':<25} {'验收':<25}")
    for m in MILESTONES:
        s = st[m]
        state = "验收通过" if s["pass"] else "验收未过" if s["accepted"] else "进行中" if s["started"] else "未开始"
        print(f"{m:<6} {state:<8} {s['started'] or '-':<25} {s['accepted'] or '-':<25}")
    n = lambda k: sum(1 for e in ev if e["ev"] == k)  # noqa: E731
    defects = [e["id"] for e in ev if e["ev"] == "defect"]
    fixed = {e["id"] for e in ev if e["ev"] == "fix"}
    overrides = sum(1 for e in ev if e["ev"] == "note" and str(e.get("text", "")).startswith("OVERRIDE"))
    print(f"变更 {n('change')} 条 / 缺陷 {len(defects)} 个（已修 {len(set(defects) & fixed)}）/ "
          f"备注 {n('note')} 条 / 覆盖门 {overrides} 次")
    print("最近事件：")
    for e in ev[-10:]:
        print(f"  {e['ts']} {e['ev']:<7} {e.get('node') or e.get('id') or '':<6} "
              f"{str(e.get('text') if e.get('text') is not None else e.get('pass'))[:80]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default=DEFAULT_WORK, help="工程目录（含 src/ docs/ tests/ logs/）")
    ap.add_argument("--log", help="日志文件（缺省 <work>/logs/construction.log）")
    sub = ap.add_subparsers(dest="sub", required=True)  # 子命令名用 sub，避免与 accept 的 --cmd 撞名

    p = sub.add_parser("start", help="节点 / 里程碑开始（里程碑受门控）")
    p.add_argument("node")
    p.add_argument("text")
    p.add_argument("--override", help="跳过前一门（须写理由）")
    p = sub.add_parser("done", help="节点完成")
    p.add_argument("node")
    p.add_argument("text")
    p = sub.add_parser("fail", help="节点失败")
    p.add_argument("node")
    p.add_argument("text")
    sub.add_parser("note").add_argument("text")
    p = sub.add_parser("change", help="变更记录（代码与文档成对）")
    p.add_argument("text")
    p.add_argument("--code", nargs="*", default=[], help="代码文件（相对 --work）")
    p.add_argument("--doc", nargs="*", default=[], help="文档文件（相对 --work）")
    p.add_argument("--docs-unchanged", help="文档无需改动的理由")
    p = sub.add_parser("accept", help="里程碑验收：命令跑两次，结果一致且 exit 0 才通过")
    p.add_argument("node")
    p.add_argument("--cmd", help='验收命令，如 "python tests/accept_P1.py"')
    p.add_argument("--cwd", help="验收命令工作目录（缺省 --work）")
    p.add_argument("--override", help="未对齐仍验收（须写理由）")
    p = sub.add_parser("defect", help="验收发现问题")
    p.add_argument("id")
    p.add_argument("text")
    p = sub.add_parser("fix", help="根因与修复")
    p.add_argument("id")
    p.add_argument("text")
    p.add_argument("--files", nargs="*", default=[])
    sub.add_parser("status", help="进度表")
    a = ap.parse_args()

    work = os.path.abspath(a.work)
    log = Log(a.log or os.path.join(work, "logs", "construction.log"))
    ev = log.events()
    if a.sub == "start":
        cmd_start(a, log, ev)
    elif a.sub == "accept":
        cmd_accept(a, log, ev)
    elif a.sub == "change":
        cmd_change(a, log, ev)
    elif a.sub == "fix":
        cmd_fix(a, log, ev)
    elif a.sub == "status":
        cmd_status(a, log, ev)
    else:
        cmd_simple(a.sub)(a, log, ev)
    return 0


if __name__ == "__main__":
    sys.exit(main())
