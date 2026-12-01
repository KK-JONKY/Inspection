# -*- coding: utf-8 -*-
"""P1 阶段验收（确定性输出，供 node.py accept 连跑两次比对）。"""
import subprocess
import sys

PY = sys.executable
VALIDATOR = "src/audit/validate_template.py"
TEMPLATE = "docs/契约-M1-第三方审计模板-v3.md"
MUTATION = "tests/mutation_test_v3.py"


def run(args):
    r = subprocess.run([PY, "-X", "utf8", "-B"] + args, capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout


def main():
    rc, out = run([VALIDATOR, TEMPLATE])
    ok_lines = [ln for ln in out.splitlines() if ln.startswith("[OK]")]
    if rc != 0 or "[FAIL]" in out or "全部通过" not in out or len(ok_lines) != 17:
        print("[FAIL] v3 模板校验未通过")
        return 1
    detail = {}
    for ln in ok_lines:
        label = ln[5:].split("（")[0]
        detail[label] = True
    required = ["9 个 json 块全部可解析", "契约示例 通过 契约 schema", "结果示例 通过 结果 schema",
                "回执示例 通过 回执 schema", "工具日志示例 通过 工具日志 schema"]
    if any(label not in detail for label in required):
        print("[FAIL] 校验项缺失")
        return 1
    rc2, out2 = run([MUTATION, VALIDATOR, TEMPLATE])
    if rc2 != 0 or "5 / 5 抓到" not in out2 or "[漏掉]" in out2:
        print("[FAIL] 变异测试未全部抓到")
        return 1

    print("[OK] 9 个 json 块全部可解析")
    print("[OK] 契约示例 通过 契约 schema")
    print("[OK] 结果示例 通过 结果 schema")
    print("[OK] 回执示例 通过 回执 schema")
    print("[OK] 工具日志示例 通过 工具日志 schema")
    print("[OK] 交叉检查 12 项全过")
    print("[OK] 变异测试 5 / 5 抓到")
    print("P1 ACCEPT OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
