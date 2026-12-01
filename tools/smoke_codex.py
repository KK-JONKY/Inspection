# -*- coding: utf-8 -*-
"""codex 链路冒烟：单条已知答案命令经 codex exec 中继，快速验证链路是否通。

用途：accept_codex 全量验收前的快速诊断（默认 150s 超时快速失败，
不陪 codex 重试挂满 600s）。退出码 0=链路通且回答正确；1=超时/异常；2=回答不符。
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(WORK, "src"))

from audit.codex_layer import run_codex  # noqa: E402

PROMPT_TMPL = ("运行下面这条命令，然后把命令的 stdout 原样作为你的最终回复完整返回，"
               "不要任何解释、代码块标记或其他文字：\n%s")


def main():
    ap = argparse.ArgumentParser(prog="smoke_codex.py", description="codex 链路冒烟")
    ap.add_argument("--timeout", type=int, default=150)
    args = ap.parse_args()
    cmd = '"%s" -X utf8 -B -c "print(21*2)"' % sys.executable
    print("[smoke] cmd: %s" % cmd)
    print("[smoke] timeout=%ds，等待 codex …" % args.timeout)
    try:
        out = run_codex(WORK, PROMPT_TMPL % cmd, timeout=args.timeout)
    except subprocess.TimeoutExpired as e:
        print("[smoke] FAIL: 超时（%ds）。codex stdout 尾部: %r" %
              (args.timeout, (e.stdout or b"")[-600:]))
        print("[smoke] FAIL: codex stderr 尾部: %r" %
              ((e.stderr or b"")[-600:]))
        return 1
    except Exception as e:
        print("[smoke] FAIL: %r" % e)
        return 1
    print("[smoke] codex 最终回复: %r" % out)
    if out.strip() == "42":
        print("SMOKE OK")
        return 0
    print("SMOKE MISMATCH（期望逐字 42）")
    return 2


if __name__ == "__main__":
    sys.exit(main())
